"""从 OCR 文本和相对位置推断商店等级及刷新状态，不执行截图或点击。"""
from __future__ import annotations

import re

from .text import normalize


def level_for_round(rounds: int) -> int:
    """仅供标注脚本用的回合粗估,**不代表真实棋手等级**。

    实测第 9 回合不买等级时玩家只有 3 级(商店概率 20/50/30),
    所以机器人不能用这个公式决定"要不要升级/能不能刷新";
    真实等级读商店"当前概率"条(见 ``read_shop_odds``)。
    """
    return min(9, 1 + (rounds - 1) // 2)


# 商店"当前概率"条就是棋手等级的权威读数:五个百分比按 1~5 费排列。
SHOP_ODDS_TABLE = {
    1: (100, 0, 0, 0, 0),
    2: (50, 50, 0, 0, 0),
    3: (20, 50, 30, 0, 0),
    4: (15, 30, 35, 20, 0),
    5: (1, 20, 40, 30, 9),
    6: (1, 9, 40, 35, 15),
}
# 整行只取"当前概率:"那一小条;再往上会把卡牌说明文字一起读进来。
SHOP_ODDS_BAND = (0.25, 0.552, 0.68, 0.06)
# 五个百分比相对"当前概率"文字左边界的横向中心(实测偏差 < 0.01)。
SHOP_ODDS_COLUMNS = (0.135, 0.195, 0.267, 0.335, 0.400)
# Vision 常把 0 认成形近字符:2U% → 20%,U%o → 0%。
ODDS_ZERO_LOOKALIKES = str.maketrans(
    {"U": "0", "O": "0", "o": "0", "Q": "0", "∞": "0", "¢": "0"}
)


def parse_shop_odds(readings: list[tuple[str, float, float]]) -> int | None:
    """把"当前概率:20% 50% 30% 0% 0%"落成棋手等级。

    读不准(没读到标题、少于两档、或同时命中两行)就返回 None:
    等级宁可按原值不动,也不能拿猜出来的等级决定要不要升级/刷新。
    """
    label = None
    for text, left, _width in readings:
        normalized = normalize(text)
        if len(normalized) >= 3 and ("率" in normalized or "概" in normalized):
            if 0.2 <= left <= 0.55 and (label is None or left < label):
                label = left
    if label is None:
        return None

    columns: dict[int, tuple[float, int]] = {}
    for text, left, width in readings:
        # 排除卡牌说明中的长句，避免把技能百分比误当商店概率。
        if len(normalize(text)) > 6:
            continue
        value = _odds_percent(text)
        if value is None:
            continue
        centre = left + width / 2 - label
        index = min(
            range(5), key=lambda i: abs(SHOP_ODDS_COLUMNS[i] - centre)
        )
        distance = abs(SHOP_ODDS_COLUMNS[index] - centre)
        if distance > 0.03:
            continue
        if index not in columns or distance < columns[index][0]:
            columns[index] = (distance, value)

    if len(columns) < 2:
        return None
    return _unique_level({index: value for index, (_, value) in columns.items()})


def _unique_level(observed: dict[int, int]) -> int | None:
    """仅接受唯一精确匹配，避免用近似等级触发消费。"""
    matches = [
        level for level, row in SHOP_ODDS_TABLE.items()
        if all(row[index] == value for index, value in observed.items())
    ]
    return matches[0] if len(matches) == 1 else None


def _odds_percent(text: str) -> int | None:
    """修正常见的 OCR 零字误读，剔除超出百分比范围的前缀噪声。"""
    if text.count("%") != 1:
        return None
    translated = text.split("%")[0].translate(ODDS_ZERO_LOOKALIKES)
    groups = re.findall(r"\d+", translated)
    if not groups:
        return None
    digits = groups[-1]
    value = int(digits)
    while value > 100 and len(digits) > 2:
        digits = digits[1:]
        value = int(digits)
    return value if value <= 100 else None


def _parse_vertical_odds(
    readings: list[tuple[str, float, float]],
) -> int | None:
    """小图标版式的竖排概率面板 → 棋手等级。

    五档按 OCR 返回的从上到下顺序读成 ``(15,30,35,20,0)``；和
    ``SHOP_ODDS_TABLE`` 逐项比较，只有唯一整行对上才返回等级。
    """
    values: list[int] = []
    for text, _left, _width in readings:
        value = _odds_percent(text)
        if value is not None:
            values.append(value)
    if len(values) != 5:
        return None
    return _unique_level(dict(enumerate(values)))


def free_refresh_count(text: str) -> int:
    """免费和临时刷新显示次数，普通刷新显示费用。读不到次数时返回零。"""
    if refresh_button_state(text) not in ("免费刷新", "临时刷新"):
        return 0
    numbers = [
        int(number)
        for number in re.findall(r"\d+", text)
        if int(number) <= 99
    ]
    return numbers[-1] if numbers else 0


def refresh_button_state(text: str) -> str:
    """优先识别临时和免费标记，无法确定时返回空串。"""
    normalized = normalize(text)
    if "临时" in normalized:
        return "临时刷新"
    if "免费" in normalized:
        return "免费刷新"
    if "刷新" in normalized:
        return "刷新"
    return ""
