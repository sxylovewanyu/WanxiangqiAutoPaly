#!/usr/bin/env python3
"""给训练用数据逐帧标注“阶段 + 应执行动作”。

阶段：备战 / 战斗 / 拍卖 / 强化选择 / 局外
动作：使用装备XX、使用锦囊XX、对XX竞价（上限 3 能量）、购买XX、出售XX、
      上阵XX、刷新商店、选择天赋XX、点击准备、等待、点击继续

用法：
    python3 annotate_actions.py            # 输出 CSV + 汇总
"""

from __future__ import annotations

import csv
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image

import annotate_bench as ab
from wanxiangqi.text import normalize
import wanxiangqi_actions as wa
import wanxiangqi_strategy as st

from wanxiangqi.paths import ROOT
DATA = ROOT / "画面当前状态确认" / "测试用数据"
OUT_CSV = DATA / "标注_动作.csv"
OUT_MD = DATA / "标注_动作_汇总.md"

STATE_OUT = "局外"

# 各状态的取词位置（整帧归一化 x, y, w, h）
ROUND_BAND = st.ROUND_BAND
HAND_BAND = (0.14, 0.94, 0.74, 0.06)
SHOP_BAND = (0.2536, 0.190, 0.4932, 0.040)
AUCTION_BAND = (0.05, 0.30, 0.90, 0.09)
TALENT_BAND = (0.15, 0.42, 0.72, 0.14)

CHUNK = 40


# ---------------------------------------------------------------------------
# 批量 OCR
# ---------------------------------------------------------------------------


def _batch_crops(items: list[tuple[str, Image.Image]]) -> dict[str, list[tuple[str, float, float]]]:
    """一次调用视觉助手读掉一批小图，返回 key → [(文字, 左边界, 宽度)]。"""
    helper = ab._vision_helper()
    out: dict[str, list[tuple[str, float, float]]] = {key: [] for key, _ in items}
    if helper is None or not items:
        return out
    with tempfile.TemporaryDirectory(prefix="wanxiangqi-anno-") as directory:
        paths: list[Path] = []
        for index, (_, crop) in enumerate(items):
            path = Path(directory) / f"{index}.png"
            crop.save(path)
            paths.append(path)
        try:
            process = subprocess.run(
                [str(helper), *[str(path) for path in paths]],
                capture_output=True,
                text=True,
                timeout=600,
            )
        except (OSError, subprocess.SubprocessError):
            return out
        readings: dict[int, str] = {}
        for line in process.stdout.splitlines():
            head, _, tail = line.partition("\t")
            try:
                readings[int(head)] = tail
            except ValueError:
                continue
    for index, (key, _) in enumerate(items):
        found: list[tuple[str, float, float]] = []
        for raw in readings.get(index, "").split("|"):
            head, _, tail = raw.rpartition("@")
            left = width = 0.0
            if head:
                try:
                    left, width = (float(value) for value in tail.split(","))
                except ValueError:
                    head = raw
            # 保留数字（回合数、能量价），只去掉空白。
            text = "".join(head.split())
            if text:
                found.append((text, left, width))
        out[key] = found
    return out


def _crop(view: Image.Image, band: tuple[float, float, float, float]) -> Image.Image:
    x, y, width, height = band
    left, top = round(view.width * x), round(view.height * y)
    return view.crop(
        (left, top, round(view.width * (x + width)), round(view.height * (y + height)))
    )


# ---------------------------------------------------------------------------
# 牌名解析
# ---------------------------------------------------------------------------


def _names(readings: list[tuple[str, float, float]]) -> list[str]:
    """OCR 读数 → 去噪的牌名（只留汉字，同一张卡只保留一条）。"""
    seen: list[str] = []
    for text, _left, width in readings:
        if width <= 0:
            continue
        name = re.sub(r"[^一-鿿]", "", text)
        if len(name) < 2:
            continue
        if name not in seen:
            seen.append(name)
    return seen


_KNOWN: set[str] | None = None


def _known() -> set[str]:
    global _KNOWN
    if _KNOWN is None:
        catalogs = wa.load_catalogs()
        _KNOWN = {
            normalize(str(item.get("name", "")))
            for items in catalogs.values()
            for item in items
        }
    return _KNOWN


def _card_kind(name: str) -> str:
    """按目录判断牌型：英雄 / 效果牌 / 装备 / 天赋牌 / 未知。"""
    match = wa._option_match(name, wa.load_catalogs())
    return str(match["category"]) if match else "未知"


# ---------------------------------------------------------------------------
# 动作决策
# ---------------------------------------------------------------------------


def must_heroes() -> list[str]:
    return st.must_heroes()


def effect_shop_pick(shop: list[str]) -> str | None:
    """商店里优先度前 20 位的锦囊牌（2026-11-30 的策略，预测用）。

    和真机走同一份排序表与同一条规则（`shop_effect_top`）：排序表是所有
    锦囊牌的整体排序，优先度完全按行号。只是标注时读不到价格，按“会买”标。
    """
    cards = [
        {"slot": index, "kind": _card_kind(name), "match_name": name, "x": 0.0}
        for index, name in enumerate(shop)
    ]
    picked = st.shop_effect_top(cards, wa.load_config())
    return str(picked[0]["match_name"]) if picked else None


def talent_order() -> dict[str, dict[str, Any]]:
    return wa.talent_priority(wa.load_config())


def decide_prep(
    bench: list[str], shop: list[str], level: int, shop_visible: bool
) -> tuple[str, str]:
    """返回 (动作, 依据)。"""
    must = must_heroes()
    kinds = {name: _card_kind(name) for name in bench}

    if "无穷镜像" in bench:
        return "使用无穷镜像", "备战席有无穷镜像（四字完全一致）"
    if "万镜" in bench:
        return "使用万镜", "备战席有万镜（棋手镜的秘技牌，拖到战场就生效）"
    # “复印机”这类消耗牌在目录里归天赋牌，但用法和锦囊一样（拖到战场）。
    effect = next((n for n in bench if kinds[n] in ("效果牌", "天赋牌")), None)
    if effect:
        return f"使用锦囊 {effect}", "备战席有锦囊牌（优先级②）"
    equip = next((n for n in bench if kinds[n] == "装备"), None)
    if equip:
        return f"使用装备 {equip}", "备战席有装备牌（优先级③）"

    if level >= 4:
        sellable = [
            n
            for n in bench
            if kinds[n] == "英雄" and n not in must and n not in MIRROR_FAMILY
        ]
        if sellable:
            return f"出售 {sellable[0]}", "四级以后：出售必拿以外的英雄牌"
        buy = next((n for n in shop if n in must), None)
        if buy:
            return f"购买 {buy}", "四级以后：商店有必拿英雄"
        effect_buy = effect_shop_pick(shop)
        if effect_buy:
            return f"购买 {effect_buy}", "四级以后：商店有优先度前 20 位的锦囊牌"
        if shop_visible:
            return "刷新商店", "四级以后：商店没有必拿英雄，刷新一次"
    else:
        buy = next((n for n in shop if n in must), None)
        if buy:
            return f"购买 {buy}", "四级以前：商店有必拿英雄"
        effect_buy = effect_shop_pick(shop)
        if effect_buy:
            return f"购买 {effect_buy}", "四级以前：商店有优先度前 20 位的锦囊牌"
        deploy = next((n for n in bench if n in must), None)
        if deploy:
            return f"上阵 {deploy}", "四级以前：备战席有必拿英雄，拖到战场"
    return "点击准备", "没有可执行的动作"


def stage_from_label(label: str) -> str:
    """训练数据的文件名就是人工确认过的阶段。"""
    if label.startswith("备战"):
        return st.STATE_PREP
    if label.startswith("战斗"):
        return st.STATE_BATTLE
    if label.startswith("拍卖") or label.startswith("第三次拍卖"):
        return st.STATE_AUCTION
    if label.startswith("强化选择"):
        return st.STATE_TALENT
    return STATE_OUT


MIRROR_FAMILY = {"镜", "镜像", "万镜", "无穷镜像"}


def resolve_bench(names: list[str]) -> tuple[list[str], int]:
    """备战席读数按目录归一（“镜亻”→“镜”、“风暴”→“风暴巨剑”）。

    认不出来的读数多半是卡面说明文字，直接丢掉；返回 (牌名, 丢弃条数)。
    """
    catalogs = wa.load_catalogs()
    resolved: list[str] = []
    dropped = 0
    for name in names:
        if name in MIRROR_FAMILY:
            canonical = name
        else:
            match = wa._option_match(name, catalogs)
            if match is None:
                dropped += 1
                continue
            canonical = str(match["item"]["name"])
        if canonical not in resolved:
            resolved.append(canonical)
    return resolved, dropped


def decide_auction(cards: list[str]) -> tuple[str, str]:
    if not cards:
        return "等待卡牌出现", "拍卖还没亮牌"
    must = must_heroes()
    heroes = [n for n in cards if _card_kind(n) == "英雄"]
    picks = [n for n in heroes if n not in must]
    if not picks:
        return "不竞价，等待拍卖结束", "拍卖栏没有必拿以外的英雄牌"
    return f"对 {picks[0]} 竞价（上限 3 能量）", "拍卖栏出现必拿以外的英雄牌"


def decide_talent(candidates: list[str]) -> tuple[str, str]:
    order = talent_order()
    ranked = [n for n in candidates if n in order]
    if not ranked:
        return "选择最左侧天赋", "候选都不在排序表里，按最左侧兜底"
    best = min(ranked, key=lambda n: order[n]["order"])
    return f"选择天赋 {best}", f"天赋牌排序第 {order[best]['order'] + 1} 位"


# ---------------------------------------------------------------------------
# 采样
# ---------------------------------------------------------------------------


def _bands_for(view: Image.Image) -> dict[str, Image.Image]:
    """所有状态都读同样的几条带，阶段判断才不会被几何分类带偏。"""
    return {
        "round": _crop(view, ROUND_BAND),
        "hand": _crop(view, HAND_BAND),
        "shop": _crop(view, SHOP_BAND),
        "auction": _crop(view, AUCTION_BAND),
        "talent": _crop(view, TALENT_BAND),
    }


def main() -> int:
    rows = list(
        csv.DictReader(open(DATA / "rename_manifest.csv", encoding="utf-8-sig"))
    )
    rows.sort(key=lambda row: int(row["原帧号"]))
    catalogs = wa.load_catalogs()
    must = must_heroes()

    # 1) 阶段以文件名为准（人工确认过），几何分类留作对照
    frames: list[dict[str, Any]] = []
    for row in rows:
        path = DATA / row["新文件名"]
        view = Image.open(path).convert("RGB")
        frames.append(
            {
                "file": row["新文件名"],
                "frame": int(row["原帧号"]),
                "state": stage_from_label(row["状态"]),
                "geometry": st.classify(view),
                "view": view,
            }
        )

    # 2) 分批取词
    for start in range(0, len(frames), CHUNK):
        chunk = frames[start : start + CHUNK]
        items: list[tuple[str, Image.Image]] = []
        for frame in chunk:
            for key, crop in _bands_for(frame["view"]).items():
                items.append((f"{frame['frame']}:{key}", crop))
        readings = _batch_crops(items)
        for frame in chunk:
            frame["read"] = {
                key: _names(readings.get(f"{frame['frame']}:{key}", []))
                for key in ("hand", "shop", "auction", "talent")
            }
            frame["round_text"] = [
                text
                for text, _left, _width in readings.get(f"{frame['frame']}:round", [])
            ]

    # 3) 逐帧定阶段 + 动作
    for frame in frames:
        read = frame["read"]
        state = frame["state"]
        rounds = None
        for text in frame.get("round_text", []):
            match = re.search(r"第\s*(\d{1,2})\s*回", text)
            if match:
                rounds = int(match.group(1))
                break
        frame["rounds"] = rounds
        level = st.level_for_round(rounds) if rounds else None
        frame["level"] = level

        # 商店读数先落回目录标准名（“阿车”→阿轲），否则必拿英雄对不上。
        shop_names = []
        for raw in read["shop"]:
            canonical = wa.resolve_card_name(raw, catalogs)
            if canonical and canonical not in shop_names:
                shop_names.append(canonical)
        auction_names = [n for n in read["auction"] if normalize(n) in _known()]
        talent_names = [n for n in read["talent"] if normalize(n) in _known()]
        bench_names, dropped = resolve_bench(read["hand"])

        # 商店展开时牌名列和拍卖牌名列是同一块屏幕区域，靠“当前概率”条区分。
        shop_shown = st.find_template(frame["view"], "prob", 0.75)[1] is not None
        state = frame["state"]

        if state == st.STATE_BATTLE:
            action, reason = "等待（战斗中不操作）", "战斗阶段不操作"
        elif state == st.STATE_AUCTION:
            action, reason = decide_auction(auction_names)
        elif state == st.STATE_TALENT:
            candidates = talent_names or [
                n for n in read["talent"] if 2 <= len(n) <= 6
            ]
            talents = {n for n in candidates if _card_kind(n) == "天赋牌"}
            if len(talents) == 1:
                # 天赋已经选完，这一张只是预览卡：点空白处关掉，别再选一次。
                action = "点击空白处关闭天赋预览"
                reason = "只剩一张天赋牌，是选完后的预览页"
            else:
                action, reason = decide_talent(candidates)
            talent_names = candidates
        elif state == STATE_OUT:
            action, reason = "点击继续 / 开始下一局", "局外界面"
        else:
            shown = shop_names if shop_shown else []
            action, reason = decide_prep(bench_names, shown, level or 1, shop_shown)
            shop_names = shown
        frame["action"] = action
        frame["reason"] = reason
        if dropped:
            bench_names = bench_names + [f"（另有{dropped}条读数未识别）"]
        frame["content"] = {
            "备战席": bench_names,
            "商店": shop_names,
            "拍卖": auction_names,
            "候选": talent_names,
        }

    # 分组：同一阶段且帧号连续的算一段
    group = 1
    for index, frame in enumerate(frames):
        if index == 0:
            frame["group"] = 1
            continue
        previous = frames[index - 1]
        if (
            frame["frame"] != previous["frame"] + 1
            or frame["state"] != previous["state"]
        ):
            group += 1
        frame["group"] = group

    # 4) 输出
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "文件名",
                "原帧号",
                "分组",
                "阶段",
                "几何判定",
                "回合",
                "等级",
                "应执行动作",
                "依据",
                "读到的牌",
            ]
        )
        for frame in frames:
            content = "；".join(
                f"{key}={'、'.join(value)}" for key, value in frame["content"].items() if value
            )
            writer.writerow(
                [
                    frame["file"],
                    frame["frame"],
                    frame["group"],
                    frame["state"],
                    frame["geometry"],
                    frame["rounds"] or "",
                    frame["level"] or "",
                    frame["action"],
                    frame["reason"],
                    content,
                ]
            )

    by_state: dict[str, int] = {}
    by_action: dict[str, int] = {}
    disagreements = [
        frame for frame in frames if frame["geometry"] != frame["state"]
    ]
    for frame in frames:
        by_state[frame["state"]] = by_state.get(frame["state"], 0) + 1
        by_action[frame["action"]] = by_action.get(frame["action"], 0) + 1

    lines = ["# 训练用数据逐帧标注（阶段 + 应执行动作）", ""]
    lines.append(f"共 {len(frames)} 帧，`标注_动作.csv` 为逐帧结果。")
    lines.append("")
    lines.append("## 阶段分布")
    lines.append("")
    lines.append("| 阶段 | 帧数 |")
    lines.append("| --- | --- |")
    for state, count in sorted(by_state.items(), key=lambda kv: -kv[1]):
        lines.append(f"| {state} | {count} |")
    lines.append("")
    lines.append("## 动作分布")
    lines.append("")
    lines.append("| 动作 | 帧数 |")
    lines.append("| --- | --- |")
    for action, count in sorted(by_action.items(), key=lambda kv: -kv[1]):
        lines.append(f"| {action} | {count} |")
    lines.append("")
    lines.append("## 分组合并后的动作序列")
    lines.append("")
    lines.append("| 组 | 帧号范围 | 帧数 | 阶段 | 动作（去重） |")
    lines.append("| --- | --- | --- | --- | --- |")
    groups: dict[int, list[dict[str, Any]]] = {}
    for frame in frames:
        groups.setdefault(frame["group"], []).append(frame)
    for number, items in groups.items():
        actions = []
        for item in items:
            if item["action"] not in actions:
                actions.append(item["action"])
        states = sorted({item["state"] for item in items})
        lines.append(
            f"| {number} | {items[0]['frame']}-{items[-1]['frame']} | {len(items)} | "
            f"{'/'.join(states)} | {'；'.join(actions)} |"
        )
    lines.append("")
    lines.append("## 几何分类与标注不一致的帧")
    lines.append("")
    if disagreements:
        lines.append("| 文件名 | 原帧号 | 标注阶段 | 几何判定 |")
        lines.append("| --- | --- | --- | --- |")
        for frame in disagreements:
            lines.append(
                f"| {frame['file']} | {frame['frame']} | {frame['state']} | "
                f"{frame['geometry']} |"
            )
    else:
        lines.append("无。")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"已写出 {OUT_CSV} 和 {OUT_MD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
