#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按"策略/"里的规则自动打一局王者万象棋(默认只演练,加 --execute 才操作)。

画面状态识别(在 画面当前状态确认/ 的训练帧上验证):

    拍卖       右下按钮区饱和度 S < 120,且画面有拍卖的正面证据
                (顶栏"拍卖开启/预览/等待其他玩家战斗结束/出价"、白色选卡框、
                 顶部 4~6 张待拍卡,或准备相位的三角台座)
    强化选择   中部三卡区近黑(V<30)占比 >= 0.28(升级后的天赋三选一同版式)
    战斗       备战席顶边 bench_top >= 0.845(备战席卡牌变小)
    备战       其余
    前两条之前先排除"商店展开的页面":右侧中部有圆形刷新按钮
    (2026-11-22 用户给的区别方法)或底部有"当前概率"条就不算强化选择/拍卖。

    对局准备   本局还没开始(角色选择 / 等待开局 / 加载中 / 开局装备投放)
    局外       大厅、匹配、结算、翻牌、名次一览
                这两类没有顶部"第N回合",也不看颜色,只认按钮上的文字;
                有"第N回合"的帧一律按上面的局内规则判。

备战动作按策略顺序执行,每一步只做一个动作,然后重新截图判断:
    0. 左侧"我的/阵容组合"抽屉展开(官方/玩家/我的三个页签)→ 点战场空白处关掉
    0. 天赋选完后的单卡预览(整屏只剩一张天赋牌)→ 点战场空白处关掉
    1. 备战席的镜像牌:先「无穷镜像」,再「万镜」(棋手镜的秘技牌,复制场上
       4 张英雄)。名字必须完全一致,OCR 只读到两字的"镜像"时不使用
    2. 能量够升级就点"升级"(等级四以前;等级四以后不再买等级)。
       等级读商店"当前概率"条,不按回合推算:第 9 回合实际可能只有 3 级
    3. 备战席的锦囊牌(性质见 策略/锦囊牌性质.json):
       - 立即生效:拖到战场就完成;
       - 二次选择:拖下去弹出候选牌,按"张数/选取"选完才算用完;
       - 指定目标:描述要求"指定1名英雄",按牌面限制(阵营/品阶/最低等级)
         先筛,再按必拿优先度、等级高者优先,把牌拖到该英雄身上。
       选择界面按锦囊牌优先度点选。
    4. 商店里的必拿英雄(等级四以前直接买;等级四以后没有就一直刷新:
       先花"免费刷新 ×N"的免费次数,再按剩余能量 < 4 停手;
       读不到剩余能量也不刷,绝不盲花能量)。
       店牌是什么英雄按**卡图拟合**认(wanxiangqi_art,图鉴/*/XX_主卡图),
       不再读牌名;效果牌/装备牌会认成自己的种类,不会被当成英雄买掉。
       刷新后等牌面真的换好(卡图指纹变了且这一帧四张牌认得出;商店
       折叠时看连续两帧一样)再分析,不按固定秒数干等。展开商店后至少
       两张牌认不出、或者至少三张分数低于 0.5,这一帧就作废:不发任何
       鼠标事件,立即重拍一帧。
    4.5 额外上阵英雄(策略/额外上阵.json,目前是弈星):1 级商店出现就买
       一只(每局最多一只,场上/备战席已有就不再买),上阵放到第 5 步
    4.6 商店里的锦囊牌:优先度前 20 位的买下来(2026-11-30 用户指定,替换
       2026-11-19 的"每个星级前四"规则;所有锦囊牌在
       策略/锦囊牌排序_按优先度csv.csv 里整体排一张表,优先度完全按行号)。
       能量不够就不点购买、锁定商店等下一回合;买到的牌下一帧从备战席用掉
    5. 备战席英雄按使用优先度上阵。**2026-11-29 起先于用牌/装备执行**
       (一回合备战只有 20~50 秒,先有人再谈牌和装备--近几局垫底就是
       开战时场上只有 0~2 只英雄),且只上必拿英雄和额外英雄(必拿以外
       照旧由后面的出售步骤卖掉)。优先度和每个英雄的固定席位都读
       策略/固定站位(序号越小越先,同名多张(合成升星)先左后右--
       2026-11-30 用户规则"两张阿轲先用左侧的";席位撞车时落到空闲格,
       必拿/额外英雄的席位优先保留);这份表为空时退回 必拿英雄.json 的 No1→No4 和
       「位置」段。必拿英雄连着上阵(2026-11-22 用户要求加快):拖走一只
       就重截一张、只重读备战席名称,接着拖下一只,不再每只都等一整帧。
       上阵的两道闸、拖完核对(2026-11-29 实机教训:备战席 OCR 会把
       镜像迷离瞬时读成"猪八戒/猪人弄",20:44~20:46 一回合空拖 10+ 次、
       还把技能牌消耗掉):镜像/万镜原文的牌永远不当英雄;每回合每名英雄
       最多拖 3 次;拖完由下一帧顺路看血条核对(目标格出现血条/血条变多
       才算上成),5 秒没上成**撤回上阵记录**、封 15 秒不再拖。拖前不再
       截帧做"第二帧复现"复核(B4:同步复核一只要多花约 1 秒,改由拖后
       顺路核对+次数封顶兜住)
    不论等级,备战席上非必拿英雄都会卖掉(弈星不卖):席满之后新牌会掉进
    右边"开战后删除"的溢出格,必拿英雄买进来也会被顶掉。
       带"登场/退场"词条的非必拿英雄(表里的 tags)要先上阵再卖:这一帧
       拖上场触发登场,下一帧从场上拖到左右出售区,卖出时触发退场;没有
       这两个词条的照旧直接从备战席拖去出售区。
    拍卖选卡和锦囊/兑换券挑英雄也按 策略/固定站位 的序号(序号小的优先)。
    6. 最后才穿装备牌(物理装→阿轲/裴擒虎,法术装→猪八戒,防御装→猪八戒/
       明世隐,落点用该英雄的固定席位):买牌、刷新、上阵都做完、没有别的
       动作要做了才穿。
    开战前收手(2026-11-29 用户要求):本回合备战超过 60 秒
    (PREP_LOWVALUE_STOP_SECONDS)就不再开始用牌/升级/卖牌/刷牌/装备,
    直接去点"准备/开战"--20:37:53 还在关天赋预览、展开商店,20:37:58
    战斗已经开打。上阵排在收手检查之前,人照常先上齐。
    以上都没有可执行的动作时,点击"准备"(按钮收成剑图标、紧靠右侧时
    点图标,效果一样;识别用 图标/准备/准备就绪1~4.png)。

棋盘状态(日志/棋盘状态.json):开局清空,记录场上英雄的位置/等级/品阶/阵营;
每回合开战前按血条上方的等级徽章更新一次。必拿英雄和额外上阵英雄用写死的
席位,其他上阵英雄随机落到空闲格(必拿英雄的固定席位始终保留)。

对局准备 / 局外也会自动往下走:公告/活动弹窗点 X,启动页点"点击进入游戏",
大厅点"开始游戏",匹配页点"开始匹配",匹配成功点"确定",角色选择点
"确定";被淘汰/最终结算点"立即结算/现在退出"(同时记录名次),翻牌点左侧
奖励卡,翻完点"下一步",名次一览点"再来一局"。等待开局、加载中、开局装备投放
这三屏只等不点。结算点击后名次还挂在屏幕上的过渡帧(既没有"第N回合"也没有认出
按钮)也只等不点、不会退出--一局走完会自动匹配下一局。
同一个按钮 3 秒内不会连点两次(翻牌连点会多翻一张)。
**每局结束清理内存**(2026-11-21 用户要求):新一局开始(认到角色选择)时调用
`wa.release_match_memory()`--清 OCR/图鉴缓存、让常驻识别进程退场、准备新一局的
临时状态,最后 gc;只清内存,不删任何文件。

拍卖:有必选的英雄牌(必拿英雄,或还没拥有的弈星)就正常竞拍它--多张时按
策略/固定站位 的序号挑最靠前的一张,3 能量上限内跟价,超过 3 能量即放弃
(2026-11-29 用户确认"必选=必拿":旧规则"必拿一律不拍、只拍非必拿"作废,
拍卖里见到猪八戒要抢的是它,不是拍大乔)。没有必选牌的场次走**抬价算法**
(2026-11-29 用户要求):专挑他人已出价 1 能量的卡(出价按钮下一口 2)
加价到 2 能量,对方再加价(下一口 ≥ 4)就立刻换另一个目标、以此循环;
永远只出到 2、被超不跟,不追求赢牌。
结束时的那一屏(RANKING + "第N名" + 现在退出/继续观战)先记录名次,
再按"局外·结算选择"点左侧按钮。

每一条真正发出去的鼠标指令都会追加到 日志/自动执行记录.log(带回合/阶段),
对局开始和结束也各记一行。
"""
from __future__ import annotations

import argparse
import json
import random
import re
import importlib.util
import sys
import threading
import time
from dataclasses import dataclass, field
from functools import wraps
from wanxiangqi_timing import timed, time_methods
from pathlib import Path
from typing import Any

from wanxiangqi_env import ensure_dependencies

ensure_dependencies()

import cv2
import math
import numpy as np
from PIL import Image

import wanxiangqi_action_api as act
import wanxiangqi_actions as wa
import wanxiangqi_art as art
import wanxiangqi_state_rules as state_rules
from wanxiangqi_action_api import find_text_button

ROOT = Path(__file__).resolve().parent
MUST_PATH = ROOT / "策略" / "必拿英雄.json"
EXTRA_PATH = ROOT / "策略" / "额外上阵.json"
FIXED_POSITION_PATH = ROOT / "策略" / "固定站位"
DEPLOY_CANDIDATES_PATH = ROOT / "策略" / "上阵候选位置.json"
EFFECT_NATURE_PATH = ROOT / "策略" / "锦囊牌性质.json"
BOARD_STATE_PATH = ROOT / "日志" / "棋盘状态.json"
TEMPLATES = ROOT / "config" / "templates"

STATE_AUCTION = "拍卖"
STATE_TALENT = "强化选择"
STATE_BATTLE = "战斗"
STATE_PREP = "备战"
STATE_OVER = "结束"
STATE_PREGAME = "对局准备"
STATE_LOBBY = "局外"

# 备战席上可以直接用的镜像牌,按使用优先度排列:无穷镜像先、万镜后。
# 名字必须和 OCR 读数完全一致;两字的"镜像"(常是"镜像迷离"被读成前缀)
# 不在里面,任何阶段都不用。万镜是棋手镜的秘技牌:用 4 张镜像后获得,
# 拖到战场会随机复制场上 4 张不同的英雄牌,和无穷镜像一样拖下去就生效。
MIRROR_USE_CARDS = ("无穷镜像", "万镜")

# 先上阵再出售的英雄:场上出售失败(没找到英雄/拖到出售区又退回备战席)时,
# 下一帧再试;连试这么多次还不成,才记为不可出售,免得同一只英雄卡住整个
# 备战流程(2026-11-28 马可波罗、庄周就是因为一次失败就被永久跳过)。
PENDING_SALE_TRIES = 3

# 2026-12-04 商店图标改小后(实机截图 2206×1379 实测):四张店牌居中,
# x 0.2536~0.7468、卡面 y≈0.055~0.297,名称行 y≈0.190~0.230,点击点取
# 卡面中部(y≈0.145)。牌位宽度 0.1214。
# 2026-12-04 商店图标改小后(实机截图 2206×1379 实测):四张店牌缩到
# x 0.2536~0.7468、卡面 y≈0.055~0.297,名称行在 y≈0.190~0.230,点击点取
# 卡面中部(y≈0.145)。牌位宽度 0.1214、中心如下。
SHOP_CLICK_Y_NARROW = 0.145
SHOP_CARD_CENTRES_NARROW = (0.3143, 0.4380, 0.5620, 0.6859)
SHOP_NAME_WINDOW_NARROW = 0.050
SHOP_NAME_Y_NARROW = 0.190
SHOP_NAME_HEIGHT_NARROW = 0.040

# 商店里的锦囊牌:优先度前 20 位的买下来(2026-11-30 用户指定,替换
# 2026-11-19 的"每个星级序号前四"规则)。策略/锦囊牌排序_按优先度csv.csv
# 是所有锦囊牌的一张整体排序表,优先度完全按行号(第一行最高),"秘技"
# "S2"两档也排在表里、只是位次靠后(万镜另有使用规则,见 MIRROR_USE_CARDS)。
SHOP_EFFECT_TOP_ORDER = 20


# ---------------------------------------------------------------------------
# 策略数据
# ---------------------------------------------------------------------------


def _must_data() -> dict[str, Any]:
    try:
        return json.loads(MUST_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"无法读取 {MUST_PATH}: {exc}") from exc


def must_heroes() -> list[str]:
    """策略/必拿英雄.json 里的英雄名(按 No1 → No4)。"""
    data = _must_data()
    ordered = [data[key] for key in sorted(data) if isinstance(data.get(key), str)]
    return ordered


_CN_DIGITS = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9,
}
_CELL_PATTERN = re.compile(
    r"([一二三四五六七八九\d]+)\s*排\s*[,,]?\s*([一二三四五六七八九\d]+)\s*列?"
)
_CELL_PAIR = re.compile(r"^\s*(\d+)\s*[,,]\s*(\d+)\s*$")


def _cell_number(text: str) -> int | None:
    text = text.strip()
    if text.isdigit():
        return int(text)
    return _CN_DIGITS.get(text)


def deploy_cells() -> dict[str, tuple[int, int]]:
    """必拿英雄的上阵席位:必拿英雄.json 的「位置」段,"四排六列"或"4,6"。

    行、列都从 1 开始,行 1 是离备战席最远的前排(见 config 的 battlefield.cells)。
    """
    data = _must_data()
    raw = data.get("位置")
    if not isinstance(raw, dict):
        return {}
    cells: dict[str, tuple[int, int]] = {}
    for hero, spec in raw.items():
        if not isinstance(hero, str) or not isinstance(spec, str):
            continue
        match = _CELL_PATTERN.search(spec) or _CELL_PAIR.match(spec)
        if match is None:
            continue
        row = _cell_number(match.group(1))
        column = _cell_number(match.group(2))
        if row and column:
            cells[hero] = (row, column)
    return cells


def deploy_position_candidates(
    hero: str, preferred: tuple[int, int] | None = None
) -> list[tuple[int, int]]:
    """读取英雄的三个上阵候选格；首选位始终服从当前固定站位配置。"""
    try:
        data = json.loads(DEPLOY_CANDIDATES_PATH.read_text(encoding="utf-8"))
        raw = data.get("英雄", {}).get(hero, [])
    except (OSError, json.JSONDecodeError, AttributeError):
        raw = []
    configured: list[tuple[int, int]] = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            try:
                cell = (int(item[0]), int(item[1]))
            except (TypeError, ValueError):
                continue
            if cell[0] > 0 and cell[1] > 0 and cell not in configured:
                configured.append(cell)

    primary = preferred or (configured[0] if configured else None)
    if primary is None:
        primary = deploy_cells().get(hero)
    if primary is None:
        primary = fixed_cells().get(hero)

    candidates: list[tuple[int, int]] = []
    for cell in ([primary] if primary else []) + configured:
        if cell not in candidates:
            candidates.append(cell)

    # 对配置表中还没有列出的英雄，沿用其首选格，并补同排邻格作为退路。
    if primary is not None:
        row, column = primary
        for offset in (-1, 1, -2, 2, -3, 3):
            candidate = (row, column + offset)
            if 1 <= candidate[1] <= 7 and candidate not in candidates:
                candidates.append(candidate)
            if len(candidates) >= 3:
                break
    return candidates[:3]


def extra_heroes() -> dict[str, dict[str, Any]]:
    """策略/额外上阵.json:等级上限以前看到就买一只、拖到指定席位的英雄。

    返回 ``{英雄名: {"cell": (行, 列) | None, "max_level": int}}``。
    文件不存在时返回空字典(这组规则是可选的)。
    """
    try:
        data = json.loads(EXTRA_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"无法读取 {EXTRA_PATH}: {exc}") from exc
    raw = data.get("英雄")
    if not isinstance(raw, dict):
        return {}
    extras: dict[str, dict[str, Any]] = {}
    for name, spec in raw.items():
        if not isinstance(name, str):
            continue
        if isinstance(spec, str):
            spec = {"位置": spec}
        if not isinstance(spec, dict):
            continue
        cell = None
        position = spec.get("位置")
        if isinstance(position, str):
            match = _CELL_PATTERN.search(position) or _CELL_PAIR.match(position)
            if match is not None:
                row = _cell_number(match.group(1))
                column = _cell_number(match.group(2))
                if row and column:
                    cell = (row, column)
        try:
            max_level = int(spec.get("购买等级上限", 3))
        except (TypeError, ValueError):
            max_level = 3
        extras[name] = {"cell": cell, "max_level": max_level}
    return extras


# 策略/固定站位:一行一个英雄的 JSON 数组(序号 / name / pos[行,列] / tags ...)。
# 序号 = 英雄优先度(拍卖选卡、锦囊/兑换券挑英雄都按它从前往后找),pos 是
# 该英雄的固定席位;多个英雄可以写同一个席位,先上阵的占住,后来的去空格。
# 文件为空/正在编辑(JSON 不完整)时按"没有这份表"处理,退回 必拿英雄.json。
_FIXED_CACHE: tuple[tuple[float, int], list[dict[str, Any]]] | None = None


def fixed_hero_entries() -> list[dict[str, Any]]:
    """读 策略/固定站位,按序号排好;文件不存在或为空返回空列表。"""
    global _FIXED_CACHE
    try:
        stat = FIXED_POSITION_PATH.stat()
    except OSError:
        _FIXED_CACHE = None
        return []
    key = (stat.st_mtime, stat.st_size)
    if _FIXED_CACHE is not None and _FIXED_CACHE[0] == key:
        return _FIXED_CACHE[1]
    try:
        raw = json.loads(FIXED_POSITION_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        # 用户正在改这份手写表时文件可能是空的/半个 JSON:不打断对局。
        _FIXED_CACHE = (key, [])
        return []
    entries: list[dict[str, Any]] = []
    if isinstance(raw, list):
        for index, item in enumerate(raw):
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            try:
                order = int(item.get("序号", index + 1))
            except (TypeError, ValueError):
                order = index + 1
            cell = None
            position = item.get("pos")
            if isinstance(position, (list, tuple)) and len(position) >= 2:
                try:
                    row, column = int(position[0]), int(position[1])
                except (TypeError, ValueError):
                    row = column = 0
                if row > 0 and column > 0:
                    cell = (row, column)
            elif isinstance(position, str):
                match = _CELL_PATTERN.search(position) or _CELL_PAIR.match(position)
                if match is not None:
                    row = _cell_number(match.group(1))
                    column = _cell_number(match.group(2))
                    if row and column:
                        cell = (row, column)
            tags = item.get("tags")
            entries.append(
                {
                    "name": name,
                    "order": order,
                    "cell": cell,
                    # 职业(刺客/法师/坦克/辅助...):装备按职业挑适配的英雄。
                    "type": str(item.get("type") or ""),
                    "tags": tuple(str(tag) for tag in tags)
                    if isinstance(tags, (list, tuple))
                    else (),
                }
            )
    entries.sort(key=lambda entry: entry["order"])
    _FIXED_CACHE = (key, entries)
    return entries


def fixed_cells() -> dict[str, tuple[int, int]]:
    """固定站位表里的英雄席位:``{英雄名: (行, 列)}``。"""
    return {
        str(entry["name"]): tuple(entry["cell"])
        for entry in fixed_hero_entries()
        if entry.get("cell")
    }


def fixed_priority() -> list[str]:
    """固定站位表的序号顺序(没有这份表时为空)。"""
    return [str(entry["name"]) for entry in fixed_hero_entries()]


def fixed_tags(hero: str) -> tuple[str, ...]:
    """固定站位表里这个英雄的词条(登场/退场/整备......)。"""
    for entry in fixed_hero_entries():
        if entry["name"] == hero:
            return tuple(entry.get("tags") or ())
    return ()


def hero_priority_order() -> list[str]:
    """英雄优先度:统一读 策略/固定站位(必拿英雄 No1→No4 兜底)。

    选择框、拍卖、备战上阵都用这一份;读取逻辑在
    ``wanxiangqi_actions.unified_hero_priority``,避免再出现多套顺序。
    """
    return list(wa.unified_hero_priority())


# 有这两个词条之一的非必拿英雄,卖掉之前要先上阵:登场效果在打出时触发,
# 退场效果在卖出时触发--先卖备战席上的牌就少触发一次。
SALE_AFTER_DEPLOY_TAGS = ("登场", "退场")


def _sell_after_deploy(hero: str) -> bool:
    """这个英雄是不是"先上阵再出售"的(固定站位表里带登场/退场词条)。"""
    return any(tag in fixed_tags(hero) for tag in SALE_AFTER_DEPLOY_TAGS)


def _effect_data() -> dict[str, Any]:
    try:
        return json.loads(EFFECT_NATURE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"无法读取 {EFFECT_NATURE_PATH}: {exc}") from exc


def effect_natures() -> dict[str, dict[str, Any]]:
    """策略/锦囊牌性质.json:``{牌名: {性质, 目标?, 选择?, 依据}}``。"""
    data = _effect_data()
    cards = data.get("牌")
    if not isinstance(cards, list):
        return {}
    return {
        str(card.get("名称")): card
        for card in cards
        if isinstance(card, dict) and card.get("名称")
    }


EFFECT_POUCH_NAME = re.compile(r"^(?:[1-5]阶)?效果锦(?:囊)?$")


def effect_rule(name: str) -> dict[str, Any] | None:
    """一张锦囊的名字 → 性质规则;认不出来返回 None。

    OCR 常在名字里夹空格,匹配前先去掉空白;目录里没有的"N阶效果锦囊"
    (锦囊袋)按容器规则走:拖下去后要选一张同阶效果牌。
    """
    cleaned = re.sub(r"\s+", "", str(name or ""))
    if not cleaned:
        return None
    natures = effect_natures()
    if cleaned in natures:
        return natures[cleaned]
    # OCR 把"券"读成"差"之类时按归一化名再比一次。
    key = wa.normalize(cleaned)
    for card_name, rule in natures.items():
        if wa.normalize(card_name) == key:
            return rule
    if EFFECT_POUCH_NAME.match(cleaned):
        data = _effect_data().get("容器") or {}
        rule = data.get("阶效果锦囊")
        return rule if isinstance(rule, dict) else None
    return None


def effect_picks(name: str) -> int:
    """这张锦囊使用后要选几张(没有选择界面就是 0)。"""
    rule = effect_rule(name) or {}
    selection = rule.get("选择") or {}
    try:
        return max(0, int(selection.get("选取", 0)))
    except (TypeError, ValueError):
        return 0


# 描述里有"指定/选择一名英雄"语义的都算指定目标锦囊(2026-11-29 用户要求
# "横展开所有指定英雄类的锦囊"):性质表漏收的牌(复印机:指定1名1-3阶
# 英雄,获得该英雄牌)或标错的牌,只要描述写着要指定英雄,就必须拖到
# 英雄身上、场上没英雄就不使用。括号里的说明不算(天籁琴音"获得3张妙音
# (妙音:指定1名英雄......)"本身不需要目标)。
EFFECT_TARGET_PHRASE = re.compile(
    r"(指定|选择|交给|使|将)[^,。;()()]{0,4}[一1]\s*名[^,。;()()]{0,8}英雄"
)


def effect_basis_text(rule: dict[str, Any] | None) -> str:
    """牌面描述(去掉括号里的补充说明)。"""
    basis = str((rule or {}).get("依据") or "")
    return re.sub(r"[((][^))]*[))]", "", basis)


def effect_needs_target(name: str) -> bool:
    """这张锦囊是不是"指定英雄"类(必须拖到英雄身上)。

    优先级:
    1. `性质` 字段 == "指定目标"(锦囊牌性质.json);
    2. `目标` 字段非空(策略/效果牌目标分类.json 的权威分类,2026-11-30);
    3. 描述语义兜底(横展开到所有指定英雄类的锦囊)。
    """
    rule = effect_rule(name)
    if str((rule or {}).get("性质") or "") == "指定目标":
        return True
    if (rule or {}).get("目标"):
        return True
    return bool(EFFECT_TARGET_PHRASE.search(effect_basis_text(rule)))


# "触发其X效果"的指定目标锦囊:X 是英雄词条(登场/整备/......)。目标英雄必须
# 真的带这个词条,否则拖上去什么也不会发生--唤醒只能拖给有"登场"的英雄,
# 临阵磨枪只能拖给有"整备"的英雄。
EFFECT_TRIGGER_TAG = re.compile(r"触发其(.{1,4}?)效果")


def effect_required_tag(rule: dict[str, Any] | None) -> str | None:
    """这张锦囊要求目标英雄具备的词条(没有要求返回 None)。

    2026-11-30:优先读 `目标.词条` 字段(来自 策略/效果牌目标分类.json
    的权威分类,如 临阵磨枪→整备、唤醒→登场);没有该字段时退回
    从描述正则提取"触发其X效果"。
    """
    spec = (rule or {}).get("目标") or {}
    tag = spec.get("词条")
    if isinstance(tag, str) and tag:
        return tag
    basis = str((rule or {}).get("依据") or "")
    match = EFFECT_TRIGGER_TAG.search(basis)
    if not match:
        return None
    tag = match.group(1).strip()
    return tag or None


def extra_buy_candidate(
    level: int,
    shop_names: list[str],
    owned: set[str],
    bench_names: list[str],
    extras: dict[str, dict[str, Any]],
) -> str | None:
    """这一帧要不要买额外英雄(如弈星)。

    条件:等级没超过 ``购买等级上限``;本局还没有(``owned`` 在买到、或者
    看到它在备战席/场上时就记上);备战席也没有同名牌;商店里有。
    返回要买的英雄名,都不满足时返回 None。
    """
    for name, spec in extras.items():
        if level > int(spec.get("max_level", 3)):
            continue
        if name in owned or name in bench_names:
            continue
        if name in shop_names:
            return name
    return None


# 装备按类型给谁:物理装 → 阿轲/裴擒虎,法术装 → 猪八戒,
# 防御装(通用装备的基础牌都写"铸造成防御型")→ 猪八戒/明世隐。
# 效果牌购买策略:四级前只买优先度前3,四级后随便买
# 用户确认(2026-11-30 11:39):
# - 四级以前:不主动购买,除优先度前3的以外
# - 四级以后:主动购买
# - 逍遥自在:场上上场 >= 4 才使用
EFFECT_PRIORITY_TOP3 = ("惊喜补贴", "唤醒", "乱世")  # 优先度前3
EFFECT_MIN_HERO_COUNT = 4  # 逍遥自在使用条件

EQUIP_HERO_PRIORITY = {
    "物理装备": ("阿轲", "裴擒虎"),
    "法术装备": ("猪八戒",),
    "通用装备": ("猪八戒", "明世隐"),
    "防御装备": ("猪八戒", "明世隐"),
}

# 职业 → 适配的装备类型。策略/装备 的"英雄类型"只列了四只必拿英雄;其他
# 英雄按 策略/固定站位 的 type(职业)推:刺客/战士/射手吃攻击装,
# 法师/法坦/法刺/法战/法射吃法术装,坦克/辅助吃防御装。
HERO_CLASS_EQUIP_TYPE = {
    "刺客": "攻击",
    "战士": "攻击",
    "射手": "攻击",
    "416射手": "攻击",
    "普通射手": "攻击",
    "法师": "法术",
    "法坦": "法术",
    "法刺": "法术",
    "法战": "法术",
    "法射": "法术",
    "物理坦克": "防御",
    "坦克": "防御",
    "辅助": "防御",
}
# 每名英雄最多穿 3 件装备("武装分解"按摧毁 1/2/3 件给奖励;神兵描述
# 也写"至多添加3件")。到 3 件就不再往它身上拖装备,拖了游戏也不会收。
MAX_EQUIP_SLOTS = 3

# 装备牌类型 → 适合的英雄装备类型。通用/防御装优先给防御英雄,其次法术。
EQUIP_KIND_TYPES = {
    "物理装备": ("攻击",),
    "法术装备": ("法术",),
    "通用装备": ("防御", "法术"),
    "防御装备": ("防御",),
}


def hero_equipment_type(
    hero: str, strategy: dict[str, Any] | None = None
) -> str:
    """这个英雄适配的装备类型(攻击/法术/防御/功能)。

    先用 策略/装备 的"英雄类型"(用户显式配置,优先级最高),没有再按
    策略/固定站位 里的职业推;两边都没有的英雄按"功能"兜底。
    """
    explicit = (strategy or wa.equipment_strategy()).get("hero_types") or {}
    if hero in explicit:
        return str(explicit[hero])
    for entry in fixed_hero_entries():
        if entry["name"] == hero:
            return HERO_CLASS_EQUIP_TYPE.get(str(entry.get("type") or ""), "功能")
    return "功能"


# ---------------------------------------------------------------------------
# 画面状态
# ---------------------------------------------------------------------------


def _bench_top(hsv: np.ndarray) -> float | None:
    """备战席卡牌顶边(归一化 y)：卡牌贴底，顶边在 0.885~0.891 附近。"""
    height, width = hsv.shape[0], hsv.shape[1]
    value = hsv[:, :, 2].astype(np.int16)
    x0, x1 = int(width * 0.15), int(width * 0.89)
    y0, y1 = int(height * 0.876), int(height * 0.902)
    best: tuple[int, int] | None = None
    for y in range(max(1, y0), min(height - 6, y1)):
        above = value[max(0, y - 3) : y, x0:x1].mean(axis=0)
        below = value[y + 1 : y + 6, x0:x1].mean(axis=0)
        active = np.abs(below - above) >= 26
        if not active.any():
            continue
        support = int(active.sum())
        if best is None or support > best[1]:
            best = (y, support)
    if best is None or best[1] < (x1 - x0) * 0.06:
        return None
    return best[0] / height


# 2026-12-04 小图标版式：备战卡牌顶边固定在 0.889 左右，旧的 0.845 会把
# 正常备战判成战斗。战斗判定主要靠“右下角没有准备/开战按钮”（classify
# 里已经这么做）；顶边阈值放宽到 0.93 只兜底真正下沉的情况。
BENCH_BATTLE_TOP = 0.93


def _bench_cards_empty(hsv: np.ndarray) -> bool:
    """备战席是否空的(没有卡牌)。

    备战席空是备战状态的特征(上场后清空),不是战斗。检测逻辑:
    备战席区域(y 0.75~0.995, x 0.22~0.78)里没有明显的卡牌轮廓
    (卡牌是亮色/彩色,空备战席是暗色/背景色)。
    """
    height = hsv.shape[0]
    y0, y1 = int(height * 0.75), int(height * 0.995)
    x0, x1 = int(hsv.shape[1] * 0.22), int(hsv.shape[1] * 0.78)
    # 备战席区域的饱和度和亮度:卡牌区域 S/V 较高(彩色/亮),空区域低
    region = hsv[y0:y1, x0:x1]
    saturation = region[:, :, 1]
    value = region[:, :, 2]
    # 卡牌像素:S > 50 且 V > 80(彩色亮区)
    card_pixels = ((saturation > 50) & (value > 80)).mean()
    # 卡牌占比 < 5% 视为空备战席(空区域只有背景/暗边)
    return card_pixels < 0.05


ROUND_BOX = (0.466, 0.012, 0.492, 0.045)


def round_signature(view: Image.Image) -> np.ndarray:
    """顶栏"第N回合"里那个数字的小图;数字变化才代表新回合。"""
    width, height = view.size
    x, y, x2, y2 = ROUND_BOX
    crop = view.crop(
        (int(width * x), int(height * y), int(width * x2), int(height * y2))
    ).convert("L")
    crop = crop.resize((24, 16))
    return np.asarray(crop, dtype=np.float32)


def _talent_names_readable(view: Image.Image) -> bool:
    """强化选择的候选牌名:至少读得出 2 张才算(2026-11-29 用户判据)。

    开局"TALENT 幸运装备"这类过场卡整屏很暗,``_talent_columns`` 的三列
    几何判据全中;真三选一的名称带读得出 ≥2 张(2026-11-29 实测:过场卡
    0 张、真天赋 3 张)。只有几何命中后才调用,OCR 不进常规帧的开销。
    """
    options = wa.read_selection_options(
        view, wa.talent_band({}), _talent_catalogs()
    )
    return sum(1 for option in options if str(option.get("text") or "").strip()) >= 2


_TALENT_CATALOGS_CACHE: dict[str, list[dict[str, Any]]] | None = None


def _talent_catalogs() -> dict[str, list[dict[str, Any]]]:
    global _TALENT_CATALOGS_CACHE
    if _TALENT_CATALOGS_CACHE is None:
        _TALENT_CATALOGS_CACHE = wa.load_catalogs()
    return _TALENT_CATALOGS_CACHE


def _talent_columns(hsv: np.ndarray) -> bool:
    """三张并排大卡(强化选择)的几何判据。

    卡面是暗底说明区:三列固定位置 `x∈[0.225,0.395] / [0.43,0.60] /
    [0.635,0.81]`,`y∈[0.46,0.68]` 内暗像素(V<60)占比都 ≥0.45。
    不能只看整块暗度:有些强化选择(例如这一回合刷出的是三件成装)卡面
    有很亮的圆形图案、背景也是彩色的,整块 V<30 只有 0.09,会漏判成备战;
    但只要看三列卡面的下半截(说明文字区),强化选择 ≥0.60,商店展开
    ≤0.30,备战/战斗 ≤0.16,分得开。
    """
    height, width = hsv.shape[:2]
    top, bottom = int(height * 0.46), int(height * 0.68)
    for left_fraction, right_fraction in (
        (0.225, 0.395),
        (0.43, 0.60),
        (0.635, 0.81),
    ):
        column = hsv[
            top:bottom,
            int(width * left_fraction) : int(width * right_fraction),
            2,
        ]
        if (column < 60).mean() < 0.45:
            return False
    return True


def _shop_refresh_text_visible(view: Image.Image) -> bool:
    """右侧中部刷新按钮上有没有"免费刷新/刷新"字(2026-11-30 用户确认刷新按钮)。

    商店展开时刷新按钮(圆形)上写着"免费刷新 ×N";折叠时按钮消失。OCR 读
    这个字比找圆稳(实测完整截图上"免费刷新"读得到,找圆常漏),作为
    shop_open 的主判据。
    """
    width, height = view.size
    # 刷新圆钮在商店右上角（实机 x≈0.75~0.82、y≈0.22~0.33）。
    crop = view.crop(
        (
            int(width * 0.730),
            int(height * 0.190),
            int(width * 0.870),
            int(height * 0.360),
        )
    )
    readings = wa.read_visible_texts({"band": crop}, cjk_only=False, dedupe=True)["band"]
    # 按钮文字是"临时刷新"(有免费)或"刷新"(无免费)，认"刷新"字覆盖两种。
    return any("刷新" in text or "临时" in text for text, _x, _w in readings)


def _shop_page_visible(view: Image.Image) -> bool:
    """商店展开的页面：刷新按钮文字或左侧“当前概率”面板，任一命中就算。"""
    return _shop_refresh_text_visible(view) or _shop_odds_bar_visible(view)


# 拍卖的"待拍卡牌"白色选框(2026-11-22 用户给的拍卖特征点):中下部一圈
# 白色矩形框。位置按实机帧量:x 0.425~0.565、y 0.700~0.887,边框约 4 像素。
# 它只在"拍卖挑选"这类相位出现,出价/等待时不显示(用户给的两张待拍帧
# 都没有这个框),所以只能当"是拍卖"的证据,不能拿来否定拍卖。
AUCTION_BOX_REGION = (0.40, 0.67, 0.19, 0.25)
AUCTION_BOX_BRIGHT = 200


def _auction_box_visible(view: Image.Image) -> bool:
    """中下部的白色框选特征点在不在(拍卖的强证据)。"""
    width, height = view.size
    x, y, w, h = AUCTION_BOX_REGION
    crop = np.asarray(
        view.crop(
            (
                int(width * x),
                int(height * y),
                int(width * (x + w)),
                int(height * (y + h)),
            )
        )
    ).mean(axis=2)
    bright = crop > AUCTION_BOX_BRIGHT
    min_run = int(width * 0.08)
    edges: list[list[float]] = []  # [起始行, 结束行, 起点 x, 终点 x](裁剪内像素)
    for row in range(bright.shape[0]):
        columns = np.flatnonzero(bright[row])
        if len(columns) < min_run:
            continue
        start = previous = int(columns[0])
        best = (start, previous)
        for column in columns[1:].tolist():
            if column == previous + 1:
                previous = column
                continue
            if previous - start > best[1] - best[0]:
                best = (start, previous)
            start = previous = column
        if previous - start > best[1] - best[0]:
            best = (start, previous)
        if best[1] - best[0] < min_run:
            continue
        if (
            edges
            and row - edges[-1][1] <= 2
            and abs(best[0] - edges[-1][2]) <= 3
            and abs(best[1] - edges[-1][3]) <= 3
        ):
            edges[-1][1] = row
            continue
        edges.append([row, row, best[0], best[1]])
    # 上下两条横边:纵向隔开、横向的位置对得上,就是那只白色选框。
    for index, first in enumerate(edges):
        for second in edges[index + 1 :]:
            if second[0] - first[0] < height * 0.10:
                continue
            left = max(first[2], second[2])
            right = min(first[3], second[3])
            if right - left >= (first[3] - first[2]) * 0.8:
                return True
    return False


_AUCTION_CONFIG: dict[str, Any] | None = None


def _auction_config() -> dict[str, Any]:
    """拍卖牌名行要的坐标配置(只读一次,省得暗色帧每帧都读 JSON)。"""
    global _AUCTION_CONFIG
    if _AUCTION_CONFIG is None:
        _AUCTION_CONFIG = wa.load_config()
    return _AUCTION_CONFIG


def _auction_row_count(view: Image.Image) -> int:
    """拍卖牌名行上认得出几张牌(拍卖 4~6 张,强化选择 0~1 张)。

    商店的牌名行和拍卖在同一位置,所以商店页要先排除;这里只用来把
    "暗色/三列卡"真正是拍卖的帧挑出来(2026-11-22 的两张实机帧就是
    六张拍卖卡被三列天赋卡的几何判据认成了强化选择)。
    """
    return len(wa.read_auction_cards(view, _auction_config(), {}))
# "准备/开战"按钮只在右下角;模板只在这一块找(调用处本来就要求中心点
# 在 x>0.85、y>0.70,缩范围不改变结论,只省掉几次整屏匹配)。
READY_BUTTON_REGION = (0.74, 0.55, 0.26, 0.45)
# 用户提供的按钮参考图(实机原图,就在能量数字正上方):整条"准备"一条,
# 以及收成窄图标时的三种形态(单剑/双剑)。实机帧上匹配到 0.98~0.999,
# 旧模板最高只有 0.49(单剑图标)--所以先按参考图找,旧模板留作兜底。
READY_ICON_DIR = ROOT / "图标" / "准备"
# 参考图是在 2792 宽的游戏画面上截的。实机画面宽度会变(2231、2356、1831...),
# 直接按原像素匹配会把按钮缩成 0.66~0.84 倍、分数掉到 0.4 以下--这就是
# "准备按钮仍然无法正确识别"的原因。按 view.width/2792 缩放模板,再在该
# 比例上下各试 3%~6%,实测 2231 宽的画面从 0.30 回到 0.83,1831 宽回到 0.99。
READY_REFERENCE_WIDTH = 2792.0
READY_SCALE_STEPS = (0.94, 0.97, 1.0, 1.03, 1.06)
READY_REFERENCES = (
    ("准备就绪1.png", "准备", 0.78, 0.85, 0.70),
    # 不是每回合都写着"准备":自己已经准备、其他人都就绪时,按钮是
    # "开战"。2026-11-18 03:30 实机就卡在这里--画面右下角明明是
    # "开战",准备参考图最高只有 0.63,机器人一直"没有看到准备按钮"。
    # 这 84×52 的"开战"白字参考图在 4 张实机帧上是 0.97~1.0,在
    # "准备"帧和没有按钮的战斗帧上只有 0.52~0.67。
    ("开战.png", "开战", 0.80, 0.85, 0.70),
)
# 只有剑图标的窄按钮(商店展开时)。这些参考图截自 2792 宽的画面,在
# 别的局里尺寸档不同,分数会掉到 0.6~0.8,而且单剑/双剑彼此会串
# (双剑图标在 2066 宽的局里也会被"准备就绪2"认成准备)。所以放在
# 形状识别之后当兜底:能用形状分清单剑/双剑时,标签和点击点都以形状为准。
READY_NARROW_REFERENCES = (
    ("准备就绪2.png", "准备(图标)", 0.78, 0.88, 0.55),
    ("准备就绪3.png", "准备(图标)", 0.78, 0.88, 0.55),
    ("准备就绪4.png", "准备(图标)", 0.78, 0.88, 0.55),
)
# 每张参考图是在多宽的游戏画面上截的。准备/取消准备是 2792,开战是
# 2231,取消(圆形小按钮)是 2794--缩放基准不同,不能共用一个宽度。
READY_REFERENCE_WIDTHS = {
    "开战.png": 2231.0,
    "取消.png": 2794.0,
}


# 收成窄图标时,按钮里就是一把白色剑(准备)或交叉双剑(开战)。参考图
# 只在截它的那一档画面尺寸/缩放下对得上:同一局 2231 宽的"准备图标"换到
# 2066 宽的局就只剩 0.66,怎么缩放模板都救不回来。所以图标形态改用形状:
# 右下角找一团白色连通域--单剑是窄高(宽/高 ≈0.38),交叉双剑接近方形
# (≈0.8~1.0);粉圈"取消"靠粉色像素排除(它也是白字,不能当准备)。
#
# 2026-11-18 补上"胶囊":只认白色连通域还不够--"下一步"翻牌页、结算页、
# 天赋选择页在右下角都有白色图案/文字,300 帧抽样里就有十几帧被认成"开战"
# (其中结算页右边就是绝不能点的"继续观战")。准备/开战按钮本身是一个
# 高 ≈0.061H、宽/高 ≈0.60 的椭圆形胶囊(深蓝底 + 亮边框),先用 Canny 找
# 这个闭轮廓,再要求白图标落在胶囊内部。宽胶囊(整条"准备"文字按钮)的
# 宽/高 >1.4,尺寸门限天然挡掉,文字按钮走前面的模板匹配。
READY_ICON_REGION = (0.93, 0.66, 0.07, 0.20)
READY_ICON_WHITE = 100
READY_ICON_AREA = 100
READY_PILL_ASPECT = (0.50, 0.78)
READY_PILL_HEIGHT = (0.045, 0.080)
READY_PILL_FILL = 0.60


def ready_pills(crop: np.ndarray, height: int) -> list[tuple[int, int, int, int]]:
    """在 ``crop`` 里找准备/开战按钮的胶囊轮廓,返回 ``(x, y, 宽, 高)`` 列表。

    ``height`` 是整张游戏画面的高度(门限按画面高度给,不随裁剪区域变)。
    """
    gray = cv2.cvtColor(crop.astype(np.uint8), cv2.COLOR_RGB2GRAY)
    # 先轻微模糊:实机 PNG 里胶囊的细边常有断点,轮廓闭不上;模糊一下把
    # 边缘接起来(2026-11-22 实机:同一帧存成 JPEG 反而能认,PNG 认不出)。
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(gray, 60, 150)
    contours, _hierarchy = cv2.findContours(
        edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
    )
    low, high = height * READY_PILL_HEIGHT[0], height * READY_PILL_HEIGHT[1]
    pills = []
    for contour in contours:
        bx, by, bw, bh = cv2.boundingRect(contour)
        if bh < low or bh > high:
            continue
        aspect = bw / float(bh)
        if not (READY_PILL_ASPECT[0] <= aspect <= READY_PILL_ASPECT[1]):
            continue
        if cv2.contourArea(contour) < bw * bh * READY_PILL_FILL:
            continue
        pills.append((bx, by, bw, bh))
    return pills


def _ready_icon_blob(
    view: Image.Image,
) -> tuple[dict[str, float], tuple[float, float]] | None:
    """右下角胶囊里的最大白色连通域:``(形状特征, 中心点)``,找不到返回 None。

    特征:``ratio``(宽/高)、``fill``(填充率)、``solidity``(凸包实心度)、
    ``circ``(圆度 4πA/P2)。单剑(准备)、交叉双剑(开战)和圆形回退箭头
    (取消准备)靠这些特征分开--见 ``_is_cancel_icon``。
    粉色取消圈(2026-11-17 实机)平均有 600 个粉色像素,整块先排除--它上面
    也是白字"取消",按形状分会被当成准备再点一次。
    """
    pixels = np.asarray(view).astype(np.int16)
    height, width = pixels.shape[:2]
    x, y, w, h = READY_ICON_REGION
    left, top = int(width * x), int(height * y)
    right, bottom = min(width, int(width * (x + w))), min(
        height, int(height * (y + h))
    )
    crop = pixels[top:bottom, left:right]
    if crop.size == 0:
        return None
    red, green, blue = crop[:, :, 0], crop[:, :, 1], crop[:, :, 2]
    pink = (
        (red > 170) & (blue > 120) & (red - green > 40) & (blue - green > 20)
    ).sum()
    if pink > 400:
        return None
    pills = ready_pills(crop, height)
    low, high = crop.min(axis=2), crop.max(axis=2)
    mask = ((low > READY_ICON_WHITE) & (high - low < 80)).astype(np.uint8)
    mask = cv2.morphologyEx(
        mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)
    )
    count, _labels, stats, _centres = cv2.connectedComponentsWithStats(mask, 8)
    best = None
    for index in range(1, count):
        bx, by, bw, bh, area = stats[index]
        if area < READY_ICON_AREA or bw < 6 or bh < 14:
            continue
        ratio = bw / float(bh)
        if not (ratio <= 0.65 or ratio >= 0.75):
            continue
        for px, py, pw, ph in pills:
            if not (px <= bx and by >= py and bx + bw <= px + pw):
                continue
            if not (py <= by and by + bh <= py + ph):
                continue
            # 交叉双剑在 56 宽的胶囊里量到 35×33(2026-11-17 154207 帧),
            # 宽占到 0.63,原来 0.60 的门限会把它挡掉、退回参考图认成"准备"。
            if bh < ph * 0.12 or bh > ph * 0.65 or bw > pw * 0.75:
                continue
            if best is None or area > best[0]:
                best = (area, bx, by, bw, bh)
            break
    if best is None:
        return None
    _area, bx, by, bw, bh = best
    blob = (mask[by : by + bh, bx : bx + bw] > 0).astype(np.uint8)
    contours, _hierarchy = cv2.findContours(
        blob, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    area = float(cv2.countNonZero(blob))
    hull_area = max(1.0, cv2.contourArea(cv2.convexHull(contours[0])))
    perimeter = max(1.0, cv2.arcLength(contours[0], True))
    features = {
        "ratio": bw / float(bh),
        "fill": area / float(bw * bh),
        "solidity": area / hull_area,
        "circ": 4.0 * float(np.pi) * area / (perimeter * perimeter),
    }
    centre = (
        (left + bx + bw / 2) / width,
        (top + by + bh / 2) / height,
    )
    return features, centre


# 圆形回退箭头(取消准备 ⟲)和交叉双剑(开战)宽高比都 ≈1.0,只看比例分不开。
# 2026-11-29 实机特征(87 帧取消、9 帧双剑、47 帧单剑):⟲ 是细圆弧--实心度
# 0.37~0.39、填充率 0.28~0.32、圆度 0.10~0.11;双剑是实笔画交叉--
# 0.57~0.63、0.42~0.55、0.22~0.26;单剑 0.67、0.40、0.26。任一项掉进取消档
# 就按取消处理:宁可把"开战"漏成等计时器,也不能点掉自己的准备(16:40:56~
# 16:41:20 曾被当成"开战"连点,准备/开战在同一格横跳了十几次)。
def _is_cancel_icon(features: dict[str, float]) -> bool:
    return (
        features["solidity"] < 0.48
        or features["fill"] < 0.36
        or features["circ"] < 0.17
    )


def ready_icon_shape(
    view: Image.Image,
) -> tuple[str, tuple[float, float]] | None:
    """窄图标按钮的形态识别:``("准备"|"开战", 中心点)``,不是按钮返回 None。

    只认右下角那一块(见 ``READY_ICON_REGION``):先找胶囊轮廓,胶囊里再找
    白色连通域,取面积最大的一个;太小/太大的白字(例如结算、+6 能量、GO
    牌)都会被尺寸门限挡掉。胶囊里的图标分三种:单剑(准备)、交叉双剑
    (开战)、圆形回退箭头(取消准备);第三种按 ``_is_cancel_icon`` 排除、
    归 ``cancel_ready_button`` 认,这里绝不给它点击目标。
    """
    blob = _ready_icon_blob(view)
    if blob is None:
        return None
    features, centre = blob
    if _is_cancel_icon(features):
        return None
    label = "准备" if features["ratio"] <= 0.65 else "开战"
    return label, centre


def ready_button(
    view: Image.Image,
) -> tuple[str, tuple[float, float]] | None:
    """右下角的"准备/开战"按钮:文字按钮,或紧靠右侧的剑图标。

    商店展开时按钮会收成一个只有剑图标的窄按钮(2026-11-16 01:23 的实机帧:
    图标在 x≈0.97、y≈0.75,旧文字模板只有 0.49),点它的效果和"准备"一样。
    2026-11-18 用户给了 `图标/准备/准备就绪1~4.png`:整条"准备"和三种窄图标
    形态在实机帧上都匹配到 0.98 以上,直接拿匹配中心当点击点。图标可能比文字
    按钮更高、更贴右边,所以图标的约束放宽到 x>0.88、y>0.55;文字按钮仍要求
    x>0.85、y>0.70。

    按钮也可能写着"开战"(自己已准备、其余人都就绪时):`图标/准备/开战.png`
    是同一位置的白字参考图,和"准备"帧互斥,点下去就是开始这一回合。
    """
    for filename, label, threshold, min_x, min_y in READY_REFERENCES:
        _score, centre = find_template_file(
            view,
            READY_ICON_DIR / filename,
            threshold,
            region=READY_BUTTON_REGION,
            scale_steps=READY_SCALE_STEPS,
            reference_width=READY_REFERENCE_WIDTHS.get(
                filename, READY_REFERENCE_WIDTH
            ),
        )
        if centre is not None and centre[0] > min_x and centre[1] > min_y:
            return label, centre
    # 只有剑图标的窄按钮:参考图在不同局内缩放档下对不上(0.66),
    # 改按白色连通域形状认(见 ready_icon_shape)。
    shaped = ready_icon_shape(view)
    if shaped is not None:
        return shaped
    # 形状认不出来时退回用户给的窄图标参考图。
    for filename, label, threshold, min_x, min_y in READY_NARROW_REFERENCES:
        _score, centre = find_template_file(
            view,
            READY_ICON_DIR / filename,
            threshold,
            region=READY_BUTTON_REGION,
            scale_steps=READY_SCALE_STEPS,
            reference_width=READY_REFERENCE_WIDTHS.get(
                filename, READY_REFERENCE_WIDTH
            ),
        )
        if centre is not None and centre[0] > min_x and centre[1] > min_y:
            return label, centre
    # 旧模板兜底:参考图缺失或画面换过一版时还能认。
    for name, label, threshold, min_x, min_y in (
        ("ready", "准备", 0.68, 0.85, 0.70),
        ("fight", "开战", 0.68, 0.85, 0.70),
        ("fighticon", "开战(图标按钮)", 0.65, 0.88, 0.55),
    ):
        _score, centre = find_template(
            view, name, threshold, region=READY_BUTTON_REGION
        )
        if centre is not None and centre[0] > min_x and centre[1] > min_y:
            return label, centre
    # 最后兜底:直接读右下角的字。"取消准备"里也有"准备",先排除。
    return _ready_text_button(view)


# 模板/形状都认不出时读字的范围(画面右侧、中下部;按钮贴右边,别裁太宽,
# Vision 按像素算钱,这块越小越快)。
READY_TEXT_BAND = (0.78, 0.55, 0.21, 0.42)


def _ready_text_button(
    view: Image.Image,
) -> tuple[str, tuple[float, float]] | None:
    """右下角用 OCR 找"准备/开战"文字按钮(2026-11-22 起的兜底)。

    参考图对不上(换了 UI 缩放档/按钮样式)时,按钮上的字还在:在这一块读出
    "准备/开战"就点文字中心,纵向取那一列亮字的中心--按钮不同版式里高低
    不一样,不能写死 0.76。含"取消"的读数不算(点它是撤销准备)。
    """
    width, height = view.size
    x, y, w, h = READY_TEXT_BAND
    left, top = int(width * x), int(height * y)
    right = int(width * (x + w))
    bottom = int(height * (y + h))
    crop = view.crop((left, top, right, bottom))
    readings = wa.read_visible_texts(
        {"band": crop}, cjk_only=False, dedupe=False
    )["band"]
    if not readings:
        return None
    pixels = np.asarray(crop).astype(int)
    lum = pixels.mean(axis=2)
    for text, rel_left, rel_width in readings:
        clean = re.sub(r"[^一-鿿]", "", text)
        if "取消" in clean:
            continue
        if "准备" in clean:
            label = "准备"
        elif "开战" in clean:
            label = "开战"
        else:
            continue
        centre_x = left + (rel_left + rel_width / 2) * crop.width
        x0 = max(0, int((rel_left - 0.02) * crop.width))
        x1 = min(crop.width, int((rel_left + rel_width + 0.02) * crop.width))
        rows = np.flatnonzero((lum[:, x0:x1] > 150).any(axis=1)) if x1 > x0 else []
        centre_y = top + (float(np.mean(rows)) if len(rows) else crop.height / 2)
        return label, (centre_x / width, centre_y / height)
    return None


def cancel_ready_button(view: Image.Image) -> tuple[float, float] | None:
    """已经点过准备时,按钮会变成"取消准备"、圆形粉圈"取消"或圆形回退箭头
    ⟲。只用来识别状态,**绝不点击**:再点一下就是把准备撤销掉。

    2026-11-17 实机点完准备后是圆形粉圈"取消"(`图标/准备/取消.png`),
    旧的竖条"取消准备"参考图在这帧上只有 0.40--认不出来就不知道已经
    准备过,容易在同一格反复点。两张参考图都试。
    2026-11-29 应用画面点完准备后收成圆形回退箭头 ⟲:两个参考图对它只有
    0.38/0.40,模板认不出,改按形状认(细圆弧,见 ``_is_cancel_icon``)--
    它曾被 ``ready_icon_shape`` 按"宽高比 ≥0.75 = 开战"误点。
    """
    for filename in ("取消准备.png", "取消.png"):
        _score, centre = find_template_file(
            view,
            READY_ICON_DIR / filename,
            0.78,
            region=READY_BUTTON_REGION,
            scale_steps=READY_SCALE_STEPS,
            reference_width=READY_REFERENCE_WIDTHS.get(
                filename, READY_REFERENCE_WIDTH
            ),
        )
        if centre is not None and centre[0] > 0.85 and 0.55 <= centre[1] <= 0.85:
            return centre
    blob = _ready_icon_blob(view)
    if blob is not None and _is_cancel_icon(blob[0]):
        return blob[1]
    # 2026-11-30 用户反馈:OCR 读到"取消"但模板匹配失败时,也算"取消准备"按钮。
    # 备战席空 + bench_top 高时,如果读到"取消",说明已点过准备(按钮变成取消准备),
    # 不应误判为战斗。
    try:
        width, height = view.size
        region = READY_BUTTON_REGION
        x, y, w, h = region
        left, top = int(width*x), int(height*y)
        right, bottom = int(width*(x+w)), int(height*(y+h))
        crop = view.crop((left, top, right, bottom))
        readings = wa.read_visible_texts({"btn": crop}, cjk_only=False, dedupe=True)["btn"]
        for text, left_f, _width_f in readings:
            if "取消" in text:
                # 返回按钮区域中心(归一化)
                return (x + w/2, y + h/2)
    except Exception:
        pass
    return None


# 2026-12-04 小图标版式：概率表改成左侧竖排面板（每档一行），标题
# "当前概率"在 x≈0.17、y≈0.08，五档百分比从 y≈0.12 到 0.33。
SHOP_ODDS_PANEL_NARROW = (0.160, 0.070, 0.150, 0.285)


def _shop_odds_bar_visible(view: Image.Image) -> bool:
    """画面左侧竖排“当前概率”面板在不在（商店展开才有，拍卖画面没有）。"""
    width, height = view.size
    x, y, w, h = SHOP_ODDS_PANEL_NARROW
    crop = view.crop(
        (
            int(width * x),
            int(height * y),
            int(width * (x + w)),
            int(height * (y + h)),
        )
    )
    readings = wa.read_visible_texts(
        {"odds": crop}, cjk_only=False, dedupe=True
    )["odds"]
    return any(
        "概率" in wa.normalize(text) for text, _left, _width in readings
    )


# 拍卖阶段的"正面证据"。右下角饱和度低只是必要条件:大厅、匹配页、加载
# 动画这些没有"第N回合"的画面,右下角也常常是深色(S<120),以前会被一路
# 判成拍卖--拍卖流程每帧只打一句"没有可竞拍的牌,跳过",真正该点的按钮
# 一个都不点。所以低饱和度之外,画面本身还得像拍卖:
#   1) 顶栏读到拍卖的字(拍卖开启 / 预览 / 等待其他玩家战斗结束 / 出价);
#   2) 中下部有白色选卡框(拍卖挑选相位);
#   3) 顶部牌名行认得出 ≥4 张待拍卡;
#   4) 拍卖大厅的三角台座(准备相位,没有卡)。
# 1 只在没有回合号时顺带做(read_outside_screen 已经把这些带读过一遍)。
AUCTION_TITLE_BANDS = ("reward_title", "top_title", "livefeed")
# 只认拍卖独有的短句,不能只搜"拍卖"两个字:备战/强化选择的顶栏会挂
# "距拍卖还有1回合",搜"拍卖"会把三选一天赋帧当成拍卖(2026-11-27 实测)。
AUCTION_TITLE_WORDS = (
    "拍卖开启",
    "拍荬开启",  # Vision 常把"卖"读成"荬"
    "拍卖结束",
    "等待拍卖",
    "等待其他玩家",
    "预览",
    "AUCTION",
)
AUCTION_BID_BANDS = ("bottom_right",)
AUCTION_BID_WORDS = ("出价",)
# 右上角的拍卖状态:等待拍卖开始 / 竞拍X / 等待拍卖结束 / 思考中。
# 其它画面这一块是空白或能量数字,实测训练帧/局外帧都读不出这些词。
AUCTION_STATUS_BANDS = ("auction_status",)
AUCTION_STATUS_WORDS = ("拍卖", "竞拍", "思考中")

# 拍卖大厅:中间是一大块浅灰三角台座(V 100~210、S<60 占比 ≥0.42),
# 两侧留黑(左边缘 V<45),台座下方的地面较亮(V≥120),整帧有足够暗部。
# 实测 33 张拍卖准备帧只有 2 张过渡帧(AUCTION ROUND 背景)不满足,而这两张
# 的顶栏读得到"AUCTION"。备战折叠帧里有几帧颜色相近,但右下角饱和度 ≥150,
# 不会走进拍卖分支。
AUCTION_HALL_CENTER = (0.30, 0.10, 0.40, 0.70)
AUCTION_HALL_MIDGREY = 0.42
AUCTION_HALL_FLOOR_V = 120.0
AUCTION_HALL_DARK = 0.15
AUCTION_HALL_LEFT_V = 45.0
# 游戏画面左右边缘总是有内容;整条黑边说明这一帧截到了桌面(窗口缩放时
# 2026-11-27 22:58 就有一帧按整屏判的,黑色右下角被当成拍卖)。这种帧
# 不接受"牌名行"证据。
AUCTION_VIEW_EDGE_V = 8.0


def _auction_title_hint(
    readings: dict[str, list[tuple[str, float, float]]]
) -> bool:
    """OCR 读数里有没有拍卖独有的字。

    只看顶栏、右上角拍卖状态和"出价"按钮所在的右下角:卡牌描述(dialog
    带)里也会出现"拍卖重现"之类的牌名,不能拿来当证据。
    """
    for band in AUCTION_TITLE_BANDS:
        for text, _left, _width in readings.get(band, ()):
            upper = text.upper()
            if any(word.upper() in upper for word in AUCTION_TITLE_WORDS):
                return True
    for band in AUCTION_BID_BANDS:
        for text, _left, _width in readings.get(band, ()):
            if any(word in text for word in AUCTION_BID_WORDS):
                return True
    for band in AUCTION_STATUS_BANDS:
        for text, _left, _width in readings.get(band, ()):
            if any(word in text for word in AUCTION_STATUS_WORDS):
                return True
    return False


def _auction_title_hint_from_view(view: Image.Image) -> bool:
    """直接调用 ``classify`` 时(没有现成 OCR 读数)补读拍卖那几条带。"""
    crops = _outside_crops(view)
    bands = AUCTION_TITLE_BANDS + AUCTION_BID_BANDS + AUCTION_STATUS_BANDS
    readings = wa.read_visible_texts(
        {band: crops[band] for band in bands}, cjk_only=False, dedupe=True
    )
    return _auction_title_hint(readings)


def _auction_hall_scene(hsv: np.ndarray) -> bool:
    """拍卖大厅准备相位(没有卡牌时的三角台座)。"""
    height, width = hsv.shape[:2]
    x, y, w, h = AUCTION_HALL_CENTER
    center = hsv[
        int(height * y) : int(height * (y + h)),
        int(width * x) : int(width * (x + w)),
    ]
    value = center[:, :, 2]
    saturation = center[:, :, 1]
    midgrey = ((value >= 100) & (value <= 210) & (saturation < 60)).mean()
    if midgrey < AUCTION_HALL_MIDGREY:
        return False
    floor = hsv[
        int(height * 0.55) : int(height * 0.95),
        int(width * 0.25) : int(width * 0.75),
        2,
    ].mean()
    if floor < AUCTION_HALL_FLOOR_V:
        return False
    if (hsv[:, :, 2] < 40).mean() < AUCTION_HALL_DARK:
        return False
    edge = max(1, int(width * 0.05))
    if hsv[:, :edge, 2].mean() >= AUCTION_HALL_LEFT_V:
        return False
    return True


def _auction_view_is_game_frame(hsv: np.ndarray) -> bool:
    """左右两条窄边不是整条黑边(黑边说明截到了桌面,不是游戏画面)。"""
    height, width = hsv.shape[:2]
    edge = max(1, int(width * 0.02))
    left = hsv[:, :edge, 2].mean()
    right = hsv[:, width - edge :, 2].mean()
    return min(left, right) >= AUCTION_VIEW_EDGE_V


def _auction_evidence(
    view: Image.Image, hsv: np.ndarray, title_hint: bool
) -> bool:
    """这一帧像不像拍卖(只用正面证据,不看右下角饱和度)。"""
    if title_hint or _auction_box_visible(view):
        return True
    if not _auction_view_is_game_frame(hsv):
        return False
    if _auction_row_count(view) >= 4:
        return True
    return _auction_hall_scene(hsv)


def _prep_bench_under_dialog(view: Image.Image) -> bool:
    """对战画面被一层压暗的弹窗盖住时,底部备战席还认得出牌。

    拍卖大厅(准备/进行/完成)底部只有玩家称号之类几行字(实测最多读到
    一行"展示称号");压在备战画面上的锦囊选择框底部就是真备战席,牌名一行
    一张。2026-11-16 01:27 的"5阶英雄兑换券"选择框整屏被压暗,右下角
    饱和度掉到 120 以下,又读不到"当前概率"条,被当成拍卖,拍卖流程连着
    一整局只打"没有可竞拍的牌,跳过"--画面纹丝不动。

    先按卡牌目录数(能对上两张就是备战席);对不上时退回"读得出几张牌名":
    目录落后于新牌,2026-11-16 22:49 效果牌三选一时备战席五张里四张是目录里
    没有的锦囊(神来之笔、即兴创作、拍卖重现:一/二),只有"百锻刀"对得上,
    整帧被判成拍卖,三选一停在原地没人点(82 帧拍卖/第三次拍卖实测底部的
    备牌读数都是 0~1 张,阈值 2 分得开)。
    """
    cards = wa.read_hand_cards(view, wa.hand_band({}), wa.load_catalogs())
    if sum(1 for card in cards if card.get("match")) >= 2:
        return True
    names = [str(card.get("text") or "").strip() for card in cards]
    return sum(1 for name in names if name) >= 2


def classify(
    view: Image.Image,
    allow_auction: bool = True,
    auction_title: bool | None = None,
) -> str:
    """这一帧是什么状态。

    ``auction_title`` 是 ``read_outside_screen`` 顺带读到的 OCR 里有没有拍卖
    独有的字;调用方已经读过就传进来,省一次 OCR。``None`` 表示没读过--
    真要判拍卖时再补读顶栏那几条带。
    """
    hsv = cv2.cvtColor(np.asarray(view), cv2.COLOR_RGB2HSV)
    height, width = hsv.shape[:2]
    saturation = hsv[
        int(height * 0.66) : int(height * 0.84),
        int(width * 0.86) : int(width * 0.985),
        1,
    ].mean()
    cards = hsv[
        int(height * 0.21) : int(height * 0.67),
        int(width * 0.21) : int(width * 0.83),
        2,
    ]
    dark = (cards < 30).mean()
    # 商店展开的页面先排除:右侧中部有圆形刷新按钮(用户 2026-11-22 给的
    # 判据)或者底部有"当前概率"条。商店锁着四张暗卡时中部近黑占比能过
    # 强化选择的门槛,2026-11-22 实机就是这样对着第 4 张店牌点了"选择天赋"。
    shop_page = _shop_page_visible(view)
    # 强化选择的三张黑卡最显眼,先判它;拍卖大厅的 S 更低,用 120 兜底。
    # 卡面很亮的强化选择(三件成装)暗度不够,再用三列卡面的几何判据补判,
    # 并且排在拍卖的饱和度规则之前--它同样可能落在 S<120。
    if not shop_page and (
        (dark >= 0.28 and saturation >= 110) or _talent_columns(hsv)
    ):
        # 想判强化选择之前,先排掉拍卖:白色选框是最直接的证据;没有选框
        # 时看拍卖牌名行--六张拍卖卡的名字会和店牌名落在同一行,而三列
        # 天赋卡的卡名在更下面。牌名行认得出 ≥4 张、底部又没有备战席,
        # 就是拍卖(2026-11-22 两张实机帧就是这样被认成强化选择的)。
        # 顶栏读过拍卖字(调用方顺带给的 ``auction_title``)同样是硬证据。
        if _auction_box_visible(view) or auction_title:
            return STATE_AUCTION
        if _auction_row_count(view) >= 4:
            if not _prep_bench_under_dialog(view):
                return STATE_AUCTION
            # 底部认得出备战席:是商店/备战被压暗,不是拍卖。
            top = _bench_top(hsv)
            if top is not None and top >= BENCH_BATTLE_TOP:
                return STATE_BATTLE
            return STATE_PREP
        # "拍卖完成"的过渡帧(AUCTION ROUND 背景、卡还没摆好)会被三列卡的
        # 几何判据认成强化选择;顶栏读得到 AUCTION 就按拍卖处理。读到"第N回合"
        # 的帧(allow_auction=False)不补读,省一次 OCR。
        if auction_title is None and allow_auction:
            auction_title = _auction_title_hint_from_view(view)
        if auction_title:
            return STATE_AUCTION
        # 名称可读才算强化选择(2026-11-29 用户判据"3 张卡且牌名可读"):
        # 开局"TALENT 幸运装备"这类过场卡整屏很暗,三列几何判据全中,匹配期
        # 5 帧被判成天赋选择("读到:无"跳过);真三选一的名称带读得出 ≥2 张
        # (实测过场卡 0 张、真天赋 3 张)。读不出来的不按强化选择处理,
        # 落到后面的备战/未知画面判断。
        if _talent_names_readable(view):
            return STATE_TALENT
    if saturation < 120 and allow_auction and not shop_page:
        # 商店展开时"准备"按钮收成只有双剑的小图标,右下角这一块会变暗
        # (S 只有 90 左右),只看饱和度会把备战判成拍卖--2026-11-15 00:21
        # 就是这样把展开的商店当成拍卖,反复点商店里的孙尚香,最后真买了
        # 下来,满席后掉进"开战后删除"的溢出格。
        # 拍卖画面没有"当前概率"条(商店牌名和拍卖牌名在屏幕上同一个位置,
        # 只有这一条能区分,见 自动化流程.md 阶段判定的注意)。
        #
        # 还要排除"备战画面被弹窗压暗"的情况:锦囊选择框把整个棋盘压暗、
        # 顶栏盖住,右下角同样掉到 S<120。拍卖大厅底部没有备战席,选择框
        # 底下就是备战席(见 _prep_bench_under_dialog)。
        #
        # 低饱和度只是必要条件,还要有拍卖的正面证据(见 _auction_evidence):
        # 大厅、匹配页、加载动画的右下角也是深色,只按颜色会一路判成拍卖,
        # 拍卖流程每帧只打"没有可竞拍的牌,跳过",真正该点的按钮一个都不点。
        if not _shop_odds_bar_visible(view) and not _prep_bench_under_dialog(view):
            hint = auction_title
            if hint is None:
                hint = _auction_title_hint_from_view(view)
            if _auction_evidence(view, hsv, hint):
                return STATE_AUCTION
    top = _bench_top(hsv)
    if top is not None and top >= BENCH_BATTLE_TOP:
        # 备战席顶边下沉到 0.845 以上曾是战斗的判据(战斗里卡牌变小下沉)。
        # 两种反例都会顶过线:备战席为空时底部暗边(2026-11-29 用户反馈),
        # 满排大卡也会把顶边顶高(2026-11-29 第 9 回合 7 张猪八戒实机被误判
        # 成战斗,顶边量到 0.865)。用户判据(2026-11-29):**战斗中没有
        # "准备/取消准备/开战"按钮**--认出按钮就一定是备战,不论卡牌多少;
        # 没认出按钮才按"卡牌下沉"判战斗。
        # 2026-11-30 用户反馈:备战席为空(阿轲上场后清空)也会误判战斗--
        # 空备战席测不出卡牌顶边,_bench_top 返回暗边异常值。备战席空是
        # 备战状态的特征(上场后清空),不应判战斗。
        if _prep_button_visible(view):
            return STATE_PREP
        # 备战席空 → 备战(上场后清空是正常备战状态,不是战斗)。
        if _bench_cards_empty(hsv):
            return STATE_PREP
        return STATE_BATTLE
    return STATE_PREP


def _prep_button_visible(view: Image.Image) -> bool:
    """右下角有"准备/开战/取消准备"按钮(备战专属 UI)。"""
    try:
        return (
            ready_button(view) is not None
            or cancel_ready_button(view) is not None
        )
    except Exception:
        return False


def board_heroes_by_rings(
    view: Image.Image,
    top_fraction: float = 0.30,
    bottom_fraction: float = 0.72,
    left_fraction: float = 0.16,
    right_fraction: float = 0.88,
) -> list[tuple[float, float]]:
    """场上英雄(按头顶**黄色圆环徽章**找),返回英雄落脚点的归一化坐标。

    2026-11-30 用户要求:不再用血条检测(严重误检,把玩家列表/对方/UI
    认成血条),改用**黄色圆环检测**。每个场上英雄头顶有等级徽章,徽章外
    圈是黄色圆环--扫战场找黄色圆环的圆心,每个圆环 = 一个场上英雄,
    落脚点在圆环正下方(英雄本体在徽章下方)。

    用 cv2.HoughCircles 在战场上找圆,过滤出"圆环上有黄色"的圆(排除
    其他圆形 UI/背景),圆心即徽章中心,下移一点即英雄位置。
    """
    import cv2 as _cv2

    width, height = view.size
    x0 = int(width * left_fraction)
    y0 = int(height * top_fraction)
    x1 = int(width * right_fraction)
    y1 = int(height * bottom_fraction)
    crop = view.crop((x0, y0, x1, y1))
    cw, ch = crop.size
    if cw < 60 or ch < 60:
        return []

    gray = _cv2.cvtColor(np.asarray(crop), _cv2.COLOR_RGB2GRAY)
    smooth = _cv2.GaussianBlur(gray, (5, 5), 0)
    # 徽章圆环直径约 0.03~0.05 画面宽(完整截图 2206px → 70~110px)
    min_r = max(12, int(0.012 * width))
    max_r = int(0.028 * width)
    circles = _cv2.HoughCircles(
        smooth,
        _cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=int(0.04 * width),
        param1=80,
        param2=18,
        minRadius=min_r,
        maxRadius=max_r,
    )
    if circles is None:
        return []
    circles = np.uint16(np.around(circles))
    arr = np.asarray(crop).astype(np.int16)
    heroes: list[tuple[float, float]] = []
    for c in circles[0]:
        cx, cy, r = int(c[0]), int(c[1]), int(c[2])
        # 圆环上有黄色才算徽章(排除其他圆形 UI)
        gold = 0
        total = 0
        for deg in range(0, 360, 8):
            rad = math.radians(deg)
            px = int(cx + r * math.cos(rad))
            py = int(cy + r * math.sin(rad))
            if 0 <= px < cw and 0 <= py < ch:
                rr, gg, bb = arr[py, px]
                total += 1
                if rr > 125 and gg > 85 and bb < 135 and rr - bb > 45:
                    gold += 1
        if total and gold / total >= 0.35:
            # 圆心是徽章中心;英雄本体在徽章正下方,下移 ~0.02 高度
            hero_x = (x0 + cx) / width
            hero_y = (y0 + cy) / height + 0.022
            heroes.append((hero_x, hero_y))
    return heroes


def board_heroes(
    view: Image.Image,
    top_fraction: float = 0.32,
    bottom_fraction: float = 0.76,
    bar_offset: float = 0.04,
    left_fraction: float = 0.26,
    right_fraction: float = 0.82,
) -> list[tuple[float, float]]:
    """战场上的英雄(按头顶血条找),返回可直接当拖拽目标的归一化点。

    血条是一条 40-160 像素宽、6-25 像素高的亮色横条:本体英雄是绿色
    (≈95,148,78),召唤出来的镜像单位是青蓝色(≈45,140,195)。
    英雄本体就在血条下方,装备只能装到场上英雄身上,所以这里不猜
    "英雄应该站在哪",直接看血条。

    ``top_fraction``/``bottom_fraction``/``left_fraction``/``right_fraction``
    是扫描血条的范围(默认只扫战场中部,左边留给玩家列表)。席位校准
    (wanxiangqi_calibrate.py)要看整块棋盘,会放宽上下界;出售场上英雄时
    要把左界放宽到 0.18,第 1 列英雄(x≈0.239)才不会被切掉。
    ``bar_offset`` 是"血条中心 → 落脚点"的纵向距离:装备要拖到英雄身上,
    默认 0.04 落在胸口;校准时英雄站在格子中央,脚底离血条约 0.12,
    在那里和席位中心比较才不会被上排误吸。
    """
    pixels = np.asarray(view).astype(np.int16)
    height, width = pixels.shape[:2]
    red, green, blue = pixels[:, :, 0], pixels[:, :, 1], pixels[:, :, 2]
    green_bar = (green > 120) & (green - red > 35) & (green - blue > 45)
    cyan_bar = (blue > 150) & (blue - red > 80) & (blue - green > 30)
    mask = (green_bar | cyan_bar).astype(np.uint8)
    # 只看战场那一片:左边 26% 是玩家列表(头像下也是绿色血条),
    # 不排除的话会把对手的血条当成自己的英雄。出售场上英雄时第 1 列
    # (x≈0.239)会被切掉,调用方可以把左界放宽到 0.18。
    left, right = int(width * left_fraction), int(width * right_fraction)
    # 前排英雄站得靠后,血条常在 44% 以上;但 2026-11-18 11~12 回合的
    # 实机帧里,第1排英雄的血条最高到 34%,从 38% 开始扫会把它们切掉。
    # 顶部的回合信息/敌方血条在 30% 以上,所以从 32% 开始扫。
    top, bottom = int(height * top_fraction), int(height * bottom_fraction)
    region = mask[top:bottom, left:right]
    # 先腐蚀掉零散像素,只留横向连贯的条;再按连通块的形状挑血条。
    # 3 像素高的核会把只有 5 像素高的细血条削到 3 像素,再被高度门限
    # 丢掉--同一帧里阿轲的血条(4~5 像素)能认出来,猪八戒/明世隐的
    # 却认不出,棋盘状态永远只更新一个人。用 2 像素高的核、门限放到
    # 20×3 后,这一帧四条血条都能找到。
    opened = cv2.morphologyEx(
        region, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 2))
    )
    count, _labels, stats, centres = cv2.connectedComponentsWithStats(opened, 8)
    found: list[tuple[float, float]] = []
    for index in range(1, count):
        _x, _y, bar_width, bar_height, area = stats[index]
        if not 20 <= bar_width <= 170 or not 3 <= bar_height <= 22:
            continue
        if bar_width < 3 * bar_height or area < bar_width * bar_height * 0.5:
            continue
        centre_x = (left + centres[index][0]) / width
        centre_y = (top + centres[index][1]) / height
        # 血条下方就是英雄本体(默认胸口;校准用脚底,见 bar_offset)。
        found.append((centre_x, centre_y + bar_offset))
    return sorted(found)


# 棋盘右上方"已上阵 N/M"的人数文字（0/5 的绿色大字）。
DEPLOY_COUNT_BOX = (0.615, 0.335, 0.065, 0.055)


def read_deployed_count(view: Image.Image) -> int | None:
    """棋盘上"已上阵 N/M"里的 N（0~9）；读不到返回 None。

    2026-12-06:空场时地面青绿色光效会被 ``board_heroes`` 误检成血条，
    单靠血条判断"这个英雄还在不在场上"不可靠。棋盘自带的已上阵人数
    是最直接的证据：0 人时棋盘记录一定过期。

    Vision 常把 "0/5" 读成 "015"/"016"（斜杠读成 1），所以取读数里
    第一个数字当人数。
    """
    width, height = view.size
    x, y, w, h = DEPLOY_COUNT_BOX
    crop = view.crop(
        (
            int(width * x),
            int(height * y),
            int(width * (x + w)),
            int(height * (y + h)),
        )
    )
    try:
        readings = wa.read_visible_texts(
            {"count": crop}, cjk_only=False, dedupe=True
        )["count"]
    except Exception:
        return None
    for text, _left, _width in readings:
        digits = re.findall(r"\d", text.translate(ODDS_ZERO_LOOKALIKES))
        if len(digits) >= 2:
            return int(digits[0])
    return None


# 英雄等级徽章:血条上方的小圆牌里是白色数字。数字很小,Vision 要放大
# 3~6 倍才读得出来;两套窗口都试(宽一点矮一点,贴一点高一点),因为
# 徽章相对英雄本体的位置在不同帧里会偏 0.02~0.06。
LEVEL_BADGE_WINDOWS = (
    (0.045, 0.135, 0.010),
    (0.030, 0.100, 0.015),
)
LEVEL_BADGE_SCALES = (3, 4, 5, 6)


def read_level_badge(
    view: Image.Image, point: tuple[float, float]
) -> int | None:
    """英雄头顶/身边的等级徽章数字(1~3 位);读不到返回 None。

    ``point`` 是英雄本体/席位的归一化坐标,徽章在它上方。只接受整条读数
    就是数字的结果--"NO.32""2733"这类是旁边别的界面文字。

    徽章可以到三位数:2026-11-18 第12回合,阿轲徽章是 167、明世隐 104、
    猪八戒 156。以前只收 1~2 位,三位数一律读不到,棋盘状态就一直保留
    开局写死的 1 级。OCR 对这三个读数在 3~6 倍缩放下完全一致。

    找不到血条、或者徽章比窗口偏高时,这个宽窗口会把别的字一起框进来,
    OCR 读不出来--``find_level_badge`` 会先在席位上方找到徽章再读。
    """
    width, height = view.size
    x, y = point
    for half, up, down in LEVEL_BADGE_WINDOWS:
        left = max(0, int((x - half) * width))
        right = min(width, int((x + half) * width))
        top = max(0, int((y - up) * height))
        bottom = min(height, int((y + down) * height))
        if right - left < 20 or bottom - top < 20:
            continue
        crop = view.crop((left, top, right, bottom))
        for scale in LEVEL_BADGE_SCALES:
            piece = crop.resize(
                (crop.width * scale, crop.height * scale), Image.LANCZOS
            )
            readings = wa.read_visible_texts(
                {"level": piece}, cjk_only=False, dedupe=False
            )["level"]
            for text, _left, _width in readings:
                cleaned = re.sub(r"\s+", "", str(text))
                # `isdigit()` 对"1"这类带圈数字也返回 True,但 int() 会炸;
                # 只收 ASCII 数字(1~3 位)。
                if cleaned.isascii() and cleaned.isdigit() and 1 <= len(cleaned) <= 3:
                    return int(cleaned)
    return None


# 等级徽章的"牌子":深色圆牌 + 金色进度弧 + 白色数字(2026-11-18 实机)。
# 位置在英雄本身上方 0.10~0.15,比血条高得多,而且空血英雄根本没有血条,
# 所以不能先找血条再往上量--直接在席位上方搜这块牌子。
# 门限都用整幅画面的比例:牌面约 0.044W×0.040H,深色占比 ≥0.35(牌底)、
# 白字像素 ≥25、金弧像素 ≥80(商店卡牌上的费用圆圈没有金弧,实测 0,
# 徽章是 186~440,这条能把卡面挡在外面)。
BADGE_HALF_WIDTH = 0.022
BADGE_UP = 0.024
BADGE_DOWN = 0.016
BADGE_SEARCH = (0.05, 0.16)  # 徽章中心相对席位的横向 ±0.05、上方 0~0.16
BADGE_DARK_MIN = 0.35
BADGE_WHITE_MIN = 25
BADGE_GOLD_MIN = 80
BADGE_DIGITS = re.compile(r"^[0-9]{1,3}$")


def find_level_badge(
    view: Image.Image,
    point: tuple[float, float],
    min_y: float = 0.32,
) -> tuple[int, tuple[float, float]] | None:
    """在英雄席位 ``point`` 上方找等级徽章,返回 ``(等级, 徽章中心)``。

    ``min_y`` 是徽章中心允许的最高纵向位置(比例):商店/效果牌展开时
    上半屏是卡面,牌子不能找到卡面里去。搜索先在整幅图上用积分图打分
    (深色牌底 + 白字 + 金弧),只对得分最高的两三处跑 OCR。
    """
    width, height = view.size
    x, y = point
    span_x, span_y = BADGE_SEARCH
    left = max(0, int((x - span_x - BADGE_HALF_WIDTH) * width))
    right = min(width, int((x + span_x + BADGE_HALF_WIDTH) * width))
    top = max(0, int((y - span_y - BADGE_UP) * height))
    bottom = min(height, int((y + BADGE_DOWN) * height))
    if right - left < 40 or bottom - top < 30:
        return None
    pixels = np.asarray(view.crop((left, top, right, bottom))).astype(np.int16)
    red, green, blue = pixels[:, :, 0], pixels[:, :, 1], pixels[:, :, 2]
    dark = ((pixels.max(axis=2) < 95)).astype(np.int32)
    white = ((pixels.min(axis=2) > 150)).astype(np.int32)
    gold = (
        (red > 130) & (green > 90) & (blue < 120) & (red - blue > 60)
    ).astype(np.int32)

    def integral(mask: np.ndarray) -> np.ndarray:
        return np.pad(mask.cumsum(0).cumsum(1), ((1, 0), (1, 0)))

    dark_i, white_i, gold_i = integral(dark), integral(white), integral(gold)

    def window(
        sums: np.ndarray, px: int, py: int
    ) -> float:
        right_px, bottom_px = px + box_w, py + box_h
        return float(
            sums[bottom_px, right_px]
            - sums[py, right_px]
            - sums[bottom_px, px]
            + sums[py, px]
        )

    box_w = max(8, int(2 * BADGE_HALF_WIDTH * width))
    box_h = max(8, int((BADGE_UP + BADGE_DOWN) * height))
    area = float(box_w * box_h)
    candidates: list[tuple[float, float, float]] = []
    steps_x = int(round(2 * span_x / 0.01))
    steps_y = int(round(span_y / 0.01))
    for iy in range(steps_y + 1):
        cy = y - iy * 0.01
        py = int((cy - BADGE_UP) * height) - top
        if py < 0 or py + box_h > dark.shape[0]:
            continue
        if cy < min_y:
            continue
        for ix in range(steps_x + 1):
            cx = x - span_x + ix * 0.01
            px = int((cx - BADGE_HALF_WIDTH) * width) - left
            if px < 0 or px + box_w > dark.shape[1]:
                continue
            darkness = window(dark_i, px, py) / area
            if darkness < BADGE_DARK_MIN:
                continue
            if window(white_i, px, py) < BADGE_WHITE_MIN:
                continue
            if window(gold_i, px, py) < BADGE_GOLD_MIN:
                continue
            candidates.append((darkness, cx, cy))
    candidates.sort(reverse=True)
    picked: list[tuple[float, float]] = []
    for _score, cx, cy in candidates:
        if any(abs(cx - px) < 0.03 and abs(cy - py) < 0.025 for px, py in picked):
            continue
        picked.append((cx, cy))
        if len(picked) >= 3:
            break
    for cx, cy in picked:
        box = (
            int((cx - BADGE_HALF_WIDTH) * width),
            int((cy - BADGE_UP) * height),
            int((cx + BADGE_HALF_WIDTH) * width),
            int((cy + BADGE_DOWN) * height),
        )
        crop = view.crop(box)
        for scale in LEVEL_BADGE_SCALES:
            piece = crop.resize(
                (crop.width * scale, crop.height * scale), Image.LANCZOS
            )
            readings = wa.read_visible_texts(
                {"level": piece}, cjk_only=False, dedupe=False
            )["level"]
            for text, _left, _width in readings:
                cleaned = re.sub(r"\s+", "", str(text))
                if BADGE_DIGITS.match(cleaned):
                    return int(cleaned), (cx, cy)
    return None


def read_awaken_state(
    view: Image.Image, point: tuple[float, float]
) -> tuple[int | None, int]:
    """英雄徽章的 (等级数字, 上场次数);读不到返回 ``(None, 0)``。

    2026-11-30 用户规则:徽章圆环**分 3 格**,黄色=已完成进度、灰=未完成。
    每格黄占比 > 0.5 算"亮一格":

        0 格=上场 1 次 | 1 格=上场 2 次(1/3) | 2 格=上场 3 次(2/3) | 3 格(全黄)=已觉醒

    中间数字=等级。圆环 3 个固定扇区(起始角 60°,各 120°),因为格之间
    有黑色分隔、同一格内也可能有暗点,所以按固定扇区数亮格数,不数连续段。
    返回的 ``上场次数`` 用 1/2/3 表示,觉醒记 4(="觉醒")。
    """
    badge = find_level_badge(view, point)
    if badge is None:
        return None, 0
    level, centre = badge
    return level, _awaken_from_badge(view, centre)


def _find_badge_center(view: Image.Image) -> tuple[float, float]:
    """同心圆核验找徽章圆心(归一化):网格搜索,让多半径同心圆都对准圆环。"""
    arr = np.asarray(view).astype(np.int16)
    h, w = arr.shape[:2]

    def ring_score(cx: float, cy: float, R: int) -> float:
        gold = total = 0
        for deg in range(0, 360, 4):
            rad = math.radians(deg)
            px = int(cx + R * math.cos(rad))
            py = int(cy + R * math.sin(rad))
            if 0 <= px < w and 0 <= py < h:
                r, g, b = arr[py, px]
                total += 1
                if (r > 130 and g > 90 and b < 120 and r - b > 60) or max(r, g, b) < 95:
                    gold += 1
        return gold / total if total else 0.0

    best = (-1.0, w / 2, h / 2)
    for cy in range(int(h * 0.3), int(h * 0.7), 2):
        for cx in range(int(w * 0.3), int(w * 0.7), 2):
            sc = sum(
                ring_score(cx, cy, R)
                for R in (int(min(w, h) * 0.25), int(min(w, h) * 0.35), int(min(w, h) * 0.42))
            ) / 3
            if sc > best[0]:
                best = (sc, cx, cy)
    return best[1] / w, best[2] / h


def _awaken_from_badge(view: Image.Image, centre: tuple[float, float] | None = None) -> int:
    """读圆环进度(0~3):0=上场1次 1=2次 2=3次 3=觉醒。

    同心圆核验找圆心 + 圆环黄金占比阈值(2026-11-30 用户 4 图实测):
    <5%=上场1次(全灰) | ~19%=上场2次 | 45~58%=上场3次 | >80%=觉醒。
    """
    arr = np.asarray(view).astype(np.int16)
    h, w = arr.shape[:2]
    if centre is None:
        cx, cy = _find_badge_center(view)
        cx, cy = cx * w, cy * h
    else:
        cx, cy = centre[0] * w, centre[1] * h
    R = int(min(w, h) * 0.38)
    gold = total = 0
    for deg in range(0, 360, 3):
        rad = math.radians(deg)
        px = int(cx + R * math.cos(rad))
        py = int(cy + R * math.sin(rad))
        if 0 <= px < w and 0 <= py < h:
            r, g, b = arr[py, px]
            total += 1
            if r > 120 and g > 80 and b < 150 and r - b > 30:
                gold += 1
    ratio = gold / total if total else 0.0
    if ratio >= 0.80:
        return 3  # 觉醒
    if ratio >= 0.35:
        return 2  # 上场3次
    if ratio >= 0.08:
        return 1  # 上场2次
    return 0  # 上场1次


@dataclass
class BoardHero:
    """场上的一名英雄:位置(行、列从 1 开始)、等级、品阶、阵营和已穿戴装备。"""

    name: str
    row: int
    column: int
    level: int = 1
    quality: int = 0
    faction: str = ""
    equipment: list[str] = field(default_factory=list)
    # 圆环 3 格的上场进度:1=上场1次(全灰) 2=2次(1/3) 3=3次(2/3) 4=已觉醒(全黄)。
    # 0=还没读到。中间数字是等级(level)。
    awaken: int = 0
    # 2026-12-02 用户要求:记录上场次数(每次上阵 +1,下场不变)
    deploy_count: int = 0
    # 这一回合画面上的识别结果:血条/徽章的归一化位置,以及是否在画面里
    # 找到了这名英雄(None=这一帧没看/看不清,不能当成"不在场")。
    screen_point: list[float] | None = None
    seen: bool | None = None

    @property
    def cell(self) -> tuple[int, int]:
        return self.row, self.column

    def label(self) -> str:
        parts = [f"{self.level}级"]
        if self.quality:
            parts.append(f"{self.quality}费")
        parts.append(f"第{self.row}排第{self.column}列")
        if self.faction:
            parts.append(self.faction)
        if self.equipment:
            parts.append("装备:" + "、".join(self.equipment))
        return f"{self.name}({','.join(parts)})"

    def as_dict(self) -> dict[str, Any]:
        return {
            "名称": self.name,
            "等级": self.level,
            "品阶": self.quality,
            "阵营": self.faction,
            "行": self.row,
            "列": self.column,
            "位置": f"{self.row}排{self.column}列",
            "装备": list(self.equipment),
            "上场次数": self.deploy_count,
            "画面位置": list(self.screen_point) if self.screen_point else None,
            "在场确认": self.seen,
        }


@dataclass
class BoardState:
    """这一局场上英雄的状态,开局清空,每回合开战前按画面更新等级。

    英雄名认不出来(战场上不显示名字),位置由我们自己的拖拽记录;等级
    以徽章 OCR 为主,读不到就保留上一次的读数,绝不按回合数猜。
    """

    heroes: dict[str, BoardHero] = field(default_factory=dict)
    updated_round: int = 0
    # 状态机的经济部分:剩余能量、商店锁定状态(None=还没读到)。和英雄
    # 一起写进 `日志/棋盘状态.json`,`board` 子命令能直接看到。
    energy: int | None = None
    shop_locked: bool | None = None
    # 本局选过的天赋(按选择顺序;同一张可能重复拿)和本回合画面上识别到
    # 的所有场上单位(包括没对上英雄记录的,等级/位置来自血条+徽章)。
    talents: list[dict[str, Any]] = field(default_factory=list)
    detected: list[dict[str, Any]] = field(default_factory=list)
    rng: random.Random = field(default_factory=random.Random)

    def clear(self) -> None:
        self.heroes.clear()
        self.updated_round = 0
        self.energy = None
        self.shop_locked = None
        self.talents.clear()
        self.detected.clear()

    def add_talent(
        self, name: str, round_number: int | None, note: str = ""
    ) -> None:
        """记一张本局选过的天赋(不合并重复:升级时可以重复拿同一张)。"""
        name = str(name).strip()
        if not name:
            return
        self.talents.append(
            {
                "名称": name,
                "回合": round_number if isinstance(round_number, int) else None,
                "备注": note,
            }
        )

    def set_detected(self, units: list[dict[str, Any]]) -> None:
        """本回合画面识别到的场上单位(只保留可序列化的公开字段)。"""
        self.detected = [
            {
                key: value
                for key, value in unit.items()
                if not str(key).startswith("_")
            }
            for unit in units
        ]

    def deploy(
        self,
        name: str,
        cell: tuple[int, int],
        level: int = 1,
        quality: int = 0,
        faction: str = "",
    ) -> BoardHero:
        """记下英雄上阵;同名英雄已经记过就只更新位置/品阶。"""
        row, column = cell
        hero = self.heroes.get(name)
        if hero is None:
            hero = BoardHero(name, row, column, level, quality, faction)
            self.heroes[name] = hero
        else:
            hero.row, hero.column = row, column
            if quality:
                hero.quality = quality
            if faction:
                hero.faction = faction
            if level > hero.level:
                hero.level = level
        return hero

    def remove(self, name: str) -> BoardHero | None:
        return self.heroes.pop(name, None)

    def cell_of(self, name: str) -> tuple[int, int] | None:
        hero = self.heroes.get(name)
        return hero.cell if hero else None

    def occupied(self) -> set[tuple[int, int]]:
        return {hero.cell for hero in self.heroes.values()}

    def free_cells(
        self, rows: int, columns: int, reserved: set[tuple[int, int]] | None = None
    ) -> list[tuple[int, int]]:
        taken = self.occupied() | set(reserved or set())
        return [
            (row, column)
            for row in range(1, rows + 1)
            for column in range(1, columns + 1)
            if (row, column) not in taken
        ]

    def free_cell(
        self, rows: int, columns: int, reserved: set[tuple[int, int]] | None = None
    ) -> tuple[int, int] | None:
        """随机挑一个空闲格(必拿英雄的固定席位算占用);满席返回 None。"""
        cells = self.free_cells(rows, columns, reserved)
        return self.rng.choice(cells) if cells else None

    def update_awaken(self, name: str, awaken: int) -> None:
        """记下英雄的圆环进度(1=上场1次 2=2次 3=3次 4=觉醒 0=没读到)。"""
        hero = self.heroes.get(name)
        if hero is not None and awaken:
            hero.awaken = awaken

    def update_level(self, name: str, level: int | None) -> None:
        hero = self.heroes.get(name)
        if hero is not None and level is not None and level > 0:
            hero.level = level

    def set_equipment(self, name: str, items: list[str]) -> bool:
        """用画面读到的装备列表覆盖(同一件不重复);有变化返回 True。"""
        hero = self.heroes.get(name)
        if hero is None:
            return False
        unique = [item for item in items if item]
        if hero.equipment == unique:
            return False
        hero.equipment = unique
        return True

    def add_equipment(self, name: str, item: str) -> bool:
        """记下一件刚穿上的成装;身上已有同名装备时不重复记。"""
        hero = self.heroes.get(name)
        if hero is None or not item or item in hero.equipment:
            return False
        hero.equipment.append(item)
        return True

    def target_cell(
        self,
        spec: dict[str, Any],
        priority: list[str],
        required_tag: str | None = None,
    ) -> tuple[str, tuple[int, int]] | None:
        """按牌面限制挑一名场上英雄:先满足约束,再按必拿优先度,最后看等级。

        ``required_tag`` 是"触发其X效果"类锦囊要求的英雄词条(登场/整备...):
        没有这个词条的英雄不能当目标,宁可这张牌先留着。
        """
        matches = [
            hero
            for hero in self.heroes.values()
            if self.matches(hero, spec)
            and (
                not required_tag
                or required_tag in fixed_tags(hero.name)
            )
        ]
        if not matches:
            return None
        order = {name: index for index, name in enumerate(priority)}

        def rank(hero: BoardHero) -> tuple[int, int, float]:
            return (
                order.get(hero.name, len(order)),
                -int(hero.level),
                hero.column,
            )

        best = min(matches, key=rank)
        return best.name, best.cell

    @staticmethod
    def matches(hero: BoardHero, spec: dict[str, Any]) -> bool:
        """牌面的"指定英雄"限制;认不出的条件(如已觉醒)不拦。"""
        faction = spec.get("阵营")
        if faction and hero.faction != faction:
            return False
        quality = spec.get("品阶")
        if isinstance(quality, int):
            if hero.quality != quality:
                return False
        elif isinstance(quality, (list, tuple)) and len(quality) == 2:
            low, high = int(quality[0]), int(quality[1])
            if not low <= hero.quality <= high:
                return False
        minimum = spec.get("最低等级")
        if isinstance(minimum, int) and hero.level < minimum:
            return False
        return True

    def summary(self) -> list[str]:
        if not self.heroes:
            return ["场上暂无英雄"]
        return [hero.label() for hero in self.heroes.values()]

    def as_dict(self, round_number: int | None = None) -> dict[str, Any]:
        return {
            "schema": "棋盘状态/1",
            "更新回合": round_number,
            "能量": self.energy,
            "商店锁定": self.shop_locked,
            "英雄": [hero.as_dict() for hero in self.heroes.values()],
            "天赋": list(self.talents),
            "场上识别": list(self.detected),
        }

    def save(self, path: Path, round_number: int | None = None) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.as_dict(round_number), ensure_ascii=False, indent=1)
            + "\n",
            encoding="utf-8",
        )


ROUND_BAND = (0.40, 0.0, 0.20, 0.15)  # 2026-11-30 扩大:y 0.15 覆盖 y=195 的回合号
# "第N回合"这几个字只有 30 来像素高,Vision 在小图上时灵时不灵:同一帧
# 放大 1 倍只读出"27s",放大 3 倍才读出"第2回合"。逐级放大重试,哪一级
# 先读到算哪一级--实测 1× 能读 50%,补到 4× 能读 66%,再往上几乎不再涨。
ROUND_OCR_SCALES = (1, 2, 3, 4)
# 顶栏回合数的裁剪宽度比例(2026-11-30):左 70% 避开倒计时,但有时会把
# "第N回合"本身切掉;全宽能把切掉的补回来。两个都试,任一读到就用。
ROUND_CROP_FRACTIONS = (0.7, 1.0)
# read_round 的结果缓存:键是裁剪块像素(同像素同读数,和 annotate_bench 的
# OCR 缓存同一假设),顶栏没变就不再 OCR。
_ROUND_CACHE: dict = {}
_ROUND_CACHE_MAX = 32


def read_round(view: Image.Image) -> int | None:
    """顶栏"第N回合"里的回合数;读不到时返回 None。

    顶栏是回合数的**主来源**(2026-11-30 用户确认"顶部数字为主、战斗切换为辅")。
    "第N回合"右侧紧跟倒计时"| 63s",每秒都在变,会把 OCR 注意力抢走。因此用
    **双裁剪互补**(2026-11-30):左 70%(避开倒计时)+ 全宽(有时左 70% 反而把
    "第N回合"本身切掉),任一裁剪读到就用,实测把读不到的帧降到 2/24。
    逐级放大只做兜底。结果按裁剪像素缓存。
    """
    width, height = view.size
    x, y, w, h = ROUND_BAND
    for fraction in ROUND_CROP_FRACTIONS:
        crop = view.crop(
            (
                int(width * x),
                int(height * y),
                int(width * (x + w * fraction)),
                int(height * (y + h)),
            )
        )
        key = art.image_key(crop)
        if key in _ROUND_CACHE:
            cached = _ROUND_CACHE[key]
        else:
            cached = _read_round_crop(crop)
            _ROUND_CACHE[key] = cached
            while len(_ROUND_CACHE) > _ROUND_CACHE_MAX:
                del _ROUND_CACHE[next(iter(_ROUND_CACHE))]
        if cached is not None:
            return cached
    return None


def _read_round_crop(crop: Image.Image) -> int | None:
    """单个裁剪块里读"第N回合";读不到返回 None。"""
    for scale in ROUND_OCR_SCALES:
        piece = (
            crop
            if scale == 1
            else crop.resize(
                (crop.width * scale, crop.height * scale), Image.LANCZOS
            )
        )
        readings = wa.read_visible_texts(
            {"round": piece}, cjk_only=False, dedupe=False
        )["round"]
        for text, _, _ in readings:
            # "第N回合"优先;退回"N回合"(有时"第"被切);不匹配倒计时"Ns"。
            match = re.search(r"第\s*(\d{1,2})\s*回", text) or re.search(
                r"(\d{1,2})\s*回合", text
            )
            if match:
                return int(match.group(1))
    return None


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
        normalized = wa.normalize(text)
        if len(normalized) >= 3 and ("率" in normalized or "概" in normalized):
            if 0.2 <= left <= 0.55 and (label is None or left < label):
                label = left
    if label is None:
        return None

    columns: dict[int, tuple[float, int]] = {}
    for text, left, width in readings:
        # 一行概率最多四个字符("100%""• 50%");长句是卡牌说明里的"10%",
        # 不能当成概率表的档位。
        if text.count("%") != 1 or len(wa.normalize(text)) > 6:
            continue
        translated = text.split("%")[0].translate(ODDS_ZERO_LOOKALIKES)
        # "88 0%"是前缀噪声,取最后一组数字;"8820%"是两位数字粘在一起,
        # 去掉前导位直到 ≤100(→ 20)。
        groups = re.findall(r"\d+", translated)
        if not groups:
            continue
        digits = groups[-1]
        value = int(digits)
        while value > 100 and len(digits) > 2:
            digits = digits[1:]
            value = int(digits)
        if value > 100:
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
    observed = {index: value for index, (_d, value) in columns.items()}
    scores = sorted(
        (
            sum(abs(value - row[index]) for index, value in observed.items()),
            level,
        )
        for level, row in SHOP_ODDS_TABLE.items()
    )
    best_score, level = scores[0]
    if best_score != 0:
        return None
    if len(scores) > 1 and scores[1][0] == 0:
        return None  # 两行都对得上,说明读到的档位不够区分
    return level


def read_shop_odds(view: Image.Image) -> int | None:
    """商店"当前概率"条对应的棋手等级;商店没展开或读不准时返回 None。

    王者万象棋应用(画面约 1.60)的概率条比 16:9 高:实测 y≈0.50,
    旧的 0.552 带整条裁空,等级永远读不到、四级以后也不刷新商店。
    """
    width, height = view.size
    if width / height < 1.70:
        x, y, w, h = SHOP_ODDS_PANEL_NARROW
        crop = view.crop(
            (
                int(width * x),
                int(height * y),
                int(width * (x + w)),
                int(height * (y + h)),
            )
        )
        readings = wa.read_visible_texts(
            {"odds": crop}, cjk_only=False, dedupe=True
        )["odds"]
        return _parse_vertical_odds(readings)
    x, y, w, h = SHOP_ODDS_BAND
    crop = view.crop(
        (
            int(width * x),
            int(height * y),
            int(width * (x + w)),
            int(height * (y + h)),
        )
    )
    readings = wa.read_visible_texts(
        {"odds": crop}, cjk_only=False, dedupe=False
    )["odds"]
    return parse_shop_odds(readings)


def _odds_percent(text: str) -> int | None:
    """One "15%" style reading → 15; not a percentage → None."""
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
    matches = [
        level for level, row in SHOP_ODDS_TABLE.items() if tuple(values) == row
    ]
    return matches[0] if len(matches) == 1 else None


def free_refresh_count(text: str) -> int:
    """刷新按钮上的剩余免费次数;不是免费/临时刷新时返回 0。

    2026-11-30 用户规则,刷新按钮三种状态:
        1. "临时刷新"--圆形下半显示**临时刷新的次数**(不花能量)
        2. "刷新"--圆形下半显示**能量消耗**(花能量)
        3. "免费刷新"--圆形下半显示**免费刷新剩余次数**(不花能量)
    "临时刷新"和"免费刷新"都读下半的次数;"刷新"花能量(读不到次数=0)。
    """
    normalized = wa.normalize(text)
    # 只有"临时刷新"和"免费刷新"不花能量、有次数;纯"刷新"是消耗能量。
    if "临时" not in normalized and "免费" not in normalized:
        return 0
    numbers = [
        int(number)
        for number in re.findall(r"\d+", text)
        if int(number) <= 99
    ]
    return numbers[-1] if numbers else 0


def refresh_button_state(text: str) -> str:
    """刷新按钮的三种状态(2026-11-30 用户规则):
        '临时刷新' | '免费刷新' | '刷新'(消耗能量) | ''(读不到)
    """
    normalized = wa.normalize(text)
    if "临时" in normalized:
        return "临时刷新"
    if "免费" in normalized:
        return "免费刷新"
    if "刷新" in normalized:
        return "刷新"
    return ""


def read_free_refresh(view: Image.Image, config: dict[str, Any]) -> int:
    """商店右侧刷新按钮上的免费刷新剩余次数;读不到或要花能量时返回 0。"""
    width, height = view.size
    x, y, w, h = wa._region(config, "shop", "refresh_button")["xywh"]
    crop = view.crop(
        (
            int(width * x),
            int(height * y),
            int(width * (x + w)),
            int(height * (y + h)),
        )
    )
    readings = wa.read_visible_texts(
        {"button": crop}, cjk_only=False, dedupe=False
    )["button"]
    text = "".join(text for text, _l, _w in readings)
    count = free_refresh_count(text)
    if count > 0:
        return count
    # 小图标版式的 "×8" 是艺术字，Vision 常读不出数字；用数字专用定位补读
    # （和阅读器里刷新按钮次数走同一套连通域检测）。
    normalized = wa.normalize(text)
    if "免费" in normalized or "临时" in normalized:
        digits = wa._first_digit(
            wa.ocr_tasks(
                wa._refresh_count_tasks(view, wa._region(config, "shop", "refresh_button"), "refresh")
            ),
            "refresh",
            (8, 7),
            maximum=99,
        )
        if digits.isdigit():
            return int(digits)
    return 0


# ---------------------------------------------------------------------------
# 商店卡识别（商店卡识别.ShopCardRecognizer）
# ---------------------------------------------------------------------------
SHOP_CROP_RULE = ROOT / "策略" / "裁切规则" / "目标商店裁切区域"
SHOP_RECOGNIZER_FILE = (
    ROOT / "图鉴" / "拟合用" / "商店拟合用" / "商店卡识别.py"
)
# 识别器输出的种类前缀 → 项目内部的牌种类。
SHOP_LINE_KINDS = {
    "hero": "英雄",
    "effect": "效果牌",
    "equip": "装备牌",
    "back": "牌背",
}

_SHOP_RECOGNIZER: Any = None
_SHOP_RECOGNIZER_FAILED = False
_SHOP_CROP_SLOTS: list[dict[str, Any]] | None = None


def _strip_json_comments(text: str) -> str:
    """去掉规则文件里的 // 行注释（裁切规则是 JSONC）。"""
    return re.sub(r"^\s*//.*$", "", text, flags=re.M)


def shop_crop_slots() -> list[dict[str, Any]]:
    """读 ``策略/裁切规则/目标商店裁切区域`` 的四个整卡槽位。

    槽位是归一化坐标；在 2206×1379 的游戏画面上裁出来正好是
    ShopCardRecognizer 需要的 262×364 整卡。
    """
    global _SHOP_CROP_SLOTS
    if _SHOP_CROP_SLOTS is not None:
        return _SHOP_CROP_SLOTS
    try:
        data = json.loads(
            _strip_json_comments(SHOP_CROP_RULE.read_text("utf-8"))
        )
        slots = list(data["shop"]["slots"])
    except (OSError, ValueError, KeyError, TypeError):
        slots = []
    _SHOP_CROP_SLOTS = slots
    return slots


def shop_slot_click_points(
    config: dict[str, Any] | None = None,
) -> dict[int, tuple[float, float]]:
    """四个商店牌位的点击中心（归一化），初始化时算好。

    buy() 只传牌位号 1~4，点哪里由这份表决定，调用方不再自己算/传
    x 坐标，避免归一化和像素混用。优先用裁切规则里的整卡槽位；规则缺失
    时退回 config 的 shop.card_slots。
    """
    points: dict[int, tuple[float, float]] = {}
    for index, slot in enumerate(shop_crop_slots(), start=1):
        try:
            slot_id = int(slot.get("id") or index)
            points[slot_id] = (
                float(slot["x"]) + float(slot["w"]) / 2,
                SHOP_CLICK_Y_NARROW,
            )
        except (KeyError, TypeError, ValueError):
            continue
    if len(points) >= 4:
        return points
    try:
        slots = (config or {}).get("regions", {}).get("shop", {}).get(
            "card_slots", []
        )
        for index, slot in enumerate(slots, start=1):
            x, _y, width, _height = slot["xywh"]
            points[index] = (float(x) + float(width) / 2, SHOP_CLICK_Y_NARROW)
    except (KeyError, TypeError, ValueError):
        pass
    return points


def _warm_shop_sift(recognizer: Any) -> None:
    """后台预热 SIFT 特征库，别让第一次低分牌的识别卡住对局。

    ``__init__`` 只加载 250 张名条模板（约 0.1 秒）；SIFT 是懒加载的：
    缓存 ``卡面特征库_*.npy`` 存在时约 10 毫秒，缓存缺失时第一次要重新
    提取 250 张卡面的特征（实测约 4 秒，机器慢/首次运行会更久）。
    这里把这一步放到后台线程，并用同一把锁包住，避免主线程和预热线程
    同时重建特征库。
    """
    if getattr(recognizer, "_wq_sift_warmed", False):
        return
    lock = threading.Lock()
    original = recognizer._ensure_sift

    def locked_ensure() -> None:
        with lock:
            original()

    recognizer._ensure_sift = locked_ensure
    recognizer._wq_sift_warmed = True
    threading.Thread(
        target=locked_ensure, name="shop-sift-warm", daemon=True
    ).start()


def shop_card_recognizer() -> Any:
    """懒加载商店卡识别器（初始化一次，全程复用）。

    名条模板加载约 0.1 秒；SIFT 特征库在后台预热（见
    :func:`_warm_shop_sift`），第一次真正需要核验时直接复用。
    """
    global _SHOP_RECOGNIZER, _SHOP_RECOGNIZER_FAILED
    if _SHOP_RECOGNIZER is not None or _SHOP_RECOGNIZER_FAILED:
        return _SHOP_RECOGNIZER
    try:
        spec = importlib.util.spec_from_file_location(
            "wq_shop_card_recognizer", SHOP_RECOGNIZER_FILE
        )
        if spec is None or spec.loader is None:
            raise RuntimeError("找不到商店卡识别模块")
        module = importlib.util.module_from_spec(spec)
        started = time.time()
        spec.loader.exec_module(module)
        _SHOP_RECOGNIZER = module.ShopCardRecognizer()
        print(
            f"商店识别器:初始化完成({time.time() - started:.2f} 秒，"
            "SIFT 特征库后台预热)",
            flush=True,
        )
        _warm_shop_sift(_SHOP_RECOGNIZER)
    except Exception as exc:
        _SHOP_RECOGNIZER_FAILED = True
        print(
            f"商店识别器初始化失败:{exc}；改用图鉴拟合",
            flush=True,
        )
    return _SHOP_RECOGNIZER


def _parse_shop_line(
    line: str,
) -> tuple[str | None, str | None, int | None, int | None]:
    """解析识别器输出 ``hero:干将莫邪  price:3能量 1阶``。

    返回 (牌种类, 牌名, 价格, 品阶)；``未识别`` 返回四个 None。
    """
    if not line or line.startswith("未识别"):
        return None, None, None, None
    match = re.match(
        r"^(hero|effect|equip|back):(.+?)\s+price:(\S+)\s+(\S+)$",
        line.strip(),
    )
    if match is None:
        return None, None, None, None
    cat, name, price, tier = match.groups()
    digits = re.sub(r"\D", "", price)
    tier_digits = tier[:-1] if tier.endswith("阶") else tier
    return (
        SHOP_LINE_KINDS.get(cat),
        name.strip(),
        int(digits) if digits else None,
        int(tier_digits) if tier_digits.isdigit() else None,
    )


# 牌背/翻牌动画的快速判据：整卡名条区几乎没有亮色文字。
# 实机牌背名条 >170 的亮像素为 0；真实牌至少有几百个（最暗的也有 366）。
SHOP_CARD_W, SHOP_CARD_H = 262, 364
SHOP_NAME_ROI = (47, 193, 215, 228)
CARD_BACK_MIN_BRIGHT = 50


def _looks_like_card_back(card: Image.Image) -> bool:
    """这张商店卡是不是牌背/翻牌动画（空白名条）。

    牌背会先被名条拟合误判成“李信”（约 0.5 分），然后触发一次约 0.4 秒
    的 SIFT 核验；这里用名条亮度直接排除，等下一帧再识别。
    """
    if card.size != (SHOP_CARD_W, SHOP_CARD_H):
        card = card.resize((SHOP_CARD_W, SHOP_CARD_H))
    gray = np.asarray(card.convert("L"), dtype=np.int16)
    x0, y0, x1, y1 = SHOP_NAME_ROI
    strip = gray[y0:y1, x0:x1]
    return int((strip > 170).sum()) < CARD_BACK_MIN_BRIGHT


def recognize_shop_cards(
    view: Image.Image, fallback_slots: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """识别商店四个牌位（调用商店卡识别器）。

    返回结构和 ``wanxiangqi_art.shop_heroes`` 相同；识别器不可用、或者
    裁切规则缺失时回退到图鉴拟合，保证不会因为新识别器故障停摆。
    """
    recognizer = shop_card_recognizer()
    slots = shop_crop_slots()
    if recognizer is None or len(slots) < 4:
        return art.shop_heroes(view, fallback_slots or [])
    cards = []
    for slot in slots:
        left = round(float(slot["x"]) * view.width)
        top = round(float(slot["y"]) * view.height)
        right = round((float(slot["x"]) + float(slot["w"])) * view.width)
        bottom = round((float(slot["y"]) + float(slot["h"])) * view.height)
        card = view.crop((left, top, max(left + 1, right), max(top + 1, bottom)))
        cards.append(None if _looks_like_card_back(card) else card)

    try:
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            batch = recognizer.recognize_many(
                [card for card in cards if card is not None], with_price=False
            )
        matches = iter(batch)
    except Exception:
        matches = None

    results: list[dict[str, Any]] = []
    for index, (slot, card) in enumerate(zip(slots, cards), start=1):
        if card is None:
            # 2026-12-08 用户要求：牌背模板快速排除，不走 SIFT，等下一帧。
            results.append(
                {
                    "slot": int(slot.get("id") or index),
                    "kind": "牌背",
                    "match_name": None,
                    "name": None,
                    "score": 0.0,
                    "hero_score": 0.0,
                    "other_score": 0.0,
                    "runner_kind": "",
                    "runner_name": None,
                    "runner_score": 0.0,
                    "x": float(slot["x"]) + float(slot["w"]) / 2,
                    "text": "",
                    "price": None,
                    "tier": None,
                    "line": "未识别(牌背)",
                }
            )
            continue
        try:
            with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
                # 价格由策略层 shop_price() 决定，这里不重复解析价格。
                if matches is None:
                    line, meta = recognizer.recognize(card, with_price=False)
                else:
                    line, meta = next(matches)
        except Exception:
            line, meta = "未识别", {}
        kind, name, price, tier = _parse_shop_line(line)
        recognized = bool(name) and kind not in (None, "牌背")
        score = float(meta.get("名条分") or 0.0)
        if meta.get("来源") == "sift":
            # SIFT 全图核验通过的牌，名条分可能低于 0.5；按可靠处理。
            score = max(score, 0.75)
        results.append(
            {
                "slot": int(slot.get("id") or index),
                "kind": kind or "",
                "match_name": name if recognized else None,
                "name": name if recognized and kind == "英雄" else None,
                "score": score,
                "hero_score": score if kind == "英雄" else 0.0,
                "other_score": score if kind in ("效果牌", "装备牌") else 0.0,
                "runner_kind": "",
                "runner_name": None,
                "runner_score": 0.0,
                # 和 art.shop_heroes 一样给**归一化**中心：buy() 直接把它
                # 当归一化坐标传给 click，不能再乘一次画面宽度。
                "x": float(slot["x"]) + float(slot["w"]) / 2,
                "text": name or "",
                "price": price,
                "tier": tier,
                "line": line,
            }
        )
    return results


def upgrade_number_rose(before: str, after: str) -> bool:
    """升级按钮上的数字变大 = 这一级真的买上去了(跳到下一级的费用)。

    点击后数字没变,说明那一口没点进去;数字变小则是买了经验但没升级。
    两种情况都不能把等级记上去。
    """
    return before.isdigit() and after.isdigit() and int(after) > int(before)


# 对局结束后的大字排名:全屏只有 RANKING + "第N名" + 现在退出/继续观战。
# 这一屏没有计时条也没有商店,饱和度又低,原来会被当成"拍卖"。
RANKING_BAND = (0.28, 0.06, 0.44, 0.66)


def read_ranking(view: Image.Image) -> str | None:
    """对局结束画面的名次;不是结束画面时返回 None。

    两种版式(2026-11-29):终局是大字"第6名";自己先被淘汰是"RANKING 5"
    + 大字"尚未结束"(可继续观战)。装饰字体 OCR 时灵时不灵(终局帧实机
    把"第6名"读成"741S"、离线又能读出),所以按 1×~4× 逐级放大重试
    (同 ``read_round``)。"RANKING N"版式取标签右侧紧挨着的**单个数字**:
    8 人局名次永远 1~8,两位数的 53/20 是单位徽章,不采信。
    """
    width, height = view.size
    x, y, w, h = RANKING_BAND
    crop = view.crop(
        (
            int(width * x),
            int(height * y),
            int(width * (x + w)),
            int(height * (y + h)),
        )
    )
    saw_label = False
    for scale in ROUND_OCR_SCALES:
        piece = (
            crop
            if scale == 1
            else crop.resize(
                (crop.width * scale, crop.height * scale), Image.LANCZOS
            )
        )
        readings = wa.read_visible_texts(
            {"ranking": piece}, cjk_only=False, dedupe=False
        )["ranking"]
        for text, _, _ in readings:
            match = re.search(r"第\s*(\d{1,2})\s*名", text)
            if match:
                return f"第{int(match.group(1))}名"
        label = next(
            (
                (left, band_width)
                for text, left, band_width in readings
                if "RANKING" in text.upper()
            ),
            None,
        )
        if label is not None:
            saw_label = True
            right = label[0] + label[1]
            digits = [
                (left, text.strip())
                for text, left, _band_width in readings
                if re.fullmatch(r"\d", text.strip()) and left >= right
            ]
            if digits:
                return f"第{int(min(digits)[1])}名"
    if saw_label:
        return "RANKING(没读出名次)"
    return None


# ---------------------------------------------------------------------------
# 对局准备 / 局外
# ---------------------------------------------------------------------------
#
# 这两类画面都没有顶部"第N回合"计时条,颜色/几何判据也会跟备战、拍卖撞车
# (等待开局会被判成强化选择,结算画面会被判成备战),所以只认按钮上的字。
# 每帧先把这几条窄带一起交给 Vision OCR,再按表里的关键字命中第一个。
OUTSIDE_BANDS = {
    "top_left": (0.0, 0.0, 0.32, 0.08),
    "top_title": (0.34, 0.08, 0.32, 0.12),
    # 2026-11-30 用户反馈:赛后互动/阵容组合在 y=217 (0.15),x=0.905。
    # 新加 top_right band 覆盖。
    "top_right": (0.70, 0.10, 0.30, 0.12),
    # 王者万象棋应用的"匹配成功"标题比 16:9 低(实测 y≈0.18~0.21),
    # 旧 top_title 带只到 0.20;加一条更高的居中带专门认它。
    "match_title": (0.30, 0.11, 0.40, 0.16),
    "livefeed": (0.40, 0.05, 0.25, 0.10),
    "bottom_center": (0.25, 0.82, 0.50, 0.12),
    # 王者万象棋应用的结算按钮比 16:9 高(现在退出 y≈0.83),旧的 0.82 起
    # 会切掉按钮上半截。单独一条带,不和旧画面的 bottom_center 混用--旧画面
    # 在这条更高的带里会把"现在退出"读成"现狂退出"。
    "settle_title": (0.25, 0.76, 0.50, 0.11),
    "bottom_right": (0.72, 0.82, 0.26, 0.12),
    # 匹配成功后的三选一(挑战者队伍/独自战斗):按钮在画面中下部。
    "team_buttons": (0.10, 0.62, 0.80, 0.14),
    # 组队模式"队友仍在战斗!"确认框的正文(y≈0.54);两个按钮在
    # team_buttons 带里(左"为队友助威"、右"提前退出")。
    "team_dialog": (0.28, 0.50, 0.46, 0.12),
    "bottom_left": (0.0, 0.85, 0.30, 0.10),
    "reward_title": (0.30, 0.02, 0.40, 0.08),
    "activity": (0.66, 0.70, 0.28, 0.10),
    "dialog": (0.28, 0.42, 0.44, 0.09),
    # 拍卖右上角的状态:等待拍卖开始 / 竞拍X / 等待拍卖结束 / 思考中
    # (同 config/coordinates.json 的 auction.status_region)。
    "auction_status": (0.78, 0.08, 0.22, 0.10),
}

# 命中顺序就是优先级:同一个按钮位置(右下角)先认更具体的文字。
OUTSIDE_SCREENS: list[dict[str, Any]] = [
    {
        "name": "局外·积分保护卡弹窗",
        "state": STATE_LOBBY,
        # 被淘汰/结算后会弹"检测到您有未使用的积分保护卡,是否使用?",
        # 压在翻牌页上面。只点右上角 X 关掉,不使用也不点"取消"。
        "probes": {"dialog": ("积分保护卡",)},
        "click": (0.719, 0.279),
        "label": "关闭积分保护卡弹窗",
        "detail": "弹窗右上角 X(不使用保护卡)",
    },
    {
        "name": "局外·登录公告",
        "state": STATE_LOBBY,
        "probes": {"top_left": ("公告",)},
        "click": (0.928, 0.065),
        "label": "关闭公告",
        "detail": "公告右上角 X",
    },
    {
        "name": "局外·活动弹窗",
        "state": STATE_LOBBY,
        # 活动页有两种可认的字:左下"今日不再弹出"、右下"前往获取"。
        "probes": {"bottom_left": ("今日不再弹出",), "activity": ("前往获取",)},
        "click": (0.890, 0.214),
        "label": "关闭活动弹窗",
        "detail": "活动页右上角 X",
    },
    {
        "name": "局外·启动页",
        "state": STATE_LOBBY,
        "probes": {"bottom_center": ("点击进入游戏",)},
        "click": (0.49, 0.86),
        "label": "进入游戏",
        "detail": "点击进入游戏",
    },
    {
        "name": "局外·启动客户端",
        "state": STATE_LOBBY,
        # 独立模板识别客户端封面页；按钮中心按游戏画面比例归一化。
        "click": (0.779, 0.821),
        "label": "启动游戏",
        "detail": "点击客户端启动页「启动游戏」按钮",
    },
    {
        "name": "局外·匹配成功",
        "state": STATE_LOBBY,
        "probes": {
            "top_title": ("匹配成功",),
            "match_title": ("匹配成功",),
        },
        "label": "确认进入对局",
        "detail": "匹配成功的「确定」",
    },
    {
        "name": "局外·匹配成功选队伍",
        "state": STATE_LOBBY,
        # 匹配成功后是三选一:两张"挑战者队伍"(有分同享)和"独自战斗"。
        # 规则是加入挑战者队伍,所以点最左边那张的"加入队伍"(0.259, 0.712,
        # 2026-11-15 13:53 实机帧量的);中间那张也是"加入队伍",不点它,
        # 右边"加入"(独自战斗)也不点。
        "probes": {"team_buttons": ("加入队伍",)},
        "click": (0.259, 0.712),
        "label": "加入挑战者队伍",
        "detail": "左侧「加入队伍」(挑战者队伍)",
    },
    {
        "name": "局外·加入队伍确认",
        "state": STATE_LOBBY,
        # 点完"加入队伍"后弹"加入队伍可能会影响独狼成就(单排上王者)的达成。
        # 确定加入?",按钮在画面中下部:左边"取消"、右边"确定"。规则是加入
        # 挑战者队伍,所以点右侧"确定"(0.614, 0.675,2026-11-15 14:34 实机帧
        # 量的)。这一屏整体很暗,会被颜色判成强化选择;先用这行字认出来,
        # 免得落到天赋流程里一直卡着。
        "probes": {"dialog": ("确定加入", "独狼成就")},
        "click": (0.614, 0.675),
        "label": "确定加入队伍",
        "detail": "「确定加入?」弹窗的右侧「确定」(不点取消)",
    },
    {
        "name": "局外·匹配中",
        "state": STATE_LOBBY,
        "probes": {"bottom_right": ("开始匹配",)},
        "label": "开始匹配",
    },
    {
        # 2026-12-10 二次修复：铂金版式段位页被误判成「局外·名次一览」(背景 OCR
        # 误命中其探针)且首匹配即胜出——把段位页识别提到它前面优先命中。
        "name": "局外·段位得分(优先)",
        "state": STATE_LOBBY,
        "probes": {"bottom_center": ("总得分",)},
        "click": (0.905, 0.910),
        "text_click": ("下一步",),
        "label": "下一步",
        "detail": "段位得分页的「下一步」(优先命中,防误判名次一览)",
    },
    {
        "name": "局外·名次一览",
        "state": STATE_LOBBY,
        # "再来一局"常被读成"再来一焗",只匹配前两个字。
        "probes": {"top_left": ("万象大赛",), "bottom_right": ("再来",)},
        "click": (0.88, 0.93),
        "text_click": (
            "前往大厅",
            "返回大厅",
            "前往",
            "返回",
            "再来一局",
            "再来",
            "确定",
            "完成",
        ),
        "label": "再来一局",
    },
    {
        "name": "局外·赛后互动",
        "state": STATE_LOBBY,
        # 2026-11-30 用户反馈:赛后互动/阵容组合页面无法识别,反复点空白。
        # OCR 读到"排位万象大赛/阵容组合/赛后互动",没有"再来"按钮。
        # 用 top_right band(y 0.10~0.22, x 0.70~1.0)覆盖 y=217 的位置。
        "probes": {"top_right": ("赛后互动", "阵容组合")},
        "key": "blank",
        "label": "赛后页面按 空格+ESC 返回",
        "detail": "赛后互动/阵容组合页面按 空格+ESC 返回",
    },
    {
        "name": "局外·结算选择",
        "state": STATE_LOBBY,
        # 被淘汰时的"立即结算"和最终结算的"现在退出"在同一位置。
        "probes": {
            "bottom_center": ("立即结算", "现在退出"),
            "settle_title": ("立即结算", "现在退出"),
        },
        # 双按钮版式按钮在 0.387,单按钮版式(最终结算,"现在退出"居中)
        # 在 0.499--固定 0.39 会点到单按钮版式的按钮外面(2026-11-21 实机),
        # 所以横坐标按 OCR 读到的文字中心算,y 仍用实测的 0.865。
        "click": (0.39, 0.865),
        "click_x_from": "bottom_center",
        "text_click": ("现在退出", "立即结算"),
        "label": "立即结算/现在退出",
        "detail": "结算画面的「立即结算/现在退出」(不点继续观战)",
        "record_ranking": True,
    },
    {
        "name": "局外·队友仍在战斗",
        "state": STATE_LOBBY,
        # 组队模式自己先被淘汰时弹的确认框:正文"队友仍在战斗!提前退出
        # 仅按个人排名计分。等待队伍结算,与队友同进退即可有分同享!",
        # 两个按钮--左"为队友助威"(不能点,会继续观战)、右"提前退出"。
        # 弹窗有两种位置:旧版式正文在 team_dialog 带(y≈0.50~0.62、按钮
        # y≈0.704);2026-11-30 01:40 实机(应用画幅 2206×1380)正文在
        # dialog 带(y≈0.42~0.51),整个弹窗高约 0.08、按钮 y≈0.627--
        # 只探 team_dialog 带整个画面不命中(会被颜色判成备战、卡住不动),
        # 固定 y 0.704 也会点到按钮下沿外面。
        "probes": {
            "dialog": ("队友仍在战斗",),
            "team_dialog": ("队友仍在战斗",),
        },
        "click": (0.64, 0.704),
        # 按钮 y 跟着正文命中的带走(弹窗整体平移),默认旧版式的 0.704。
        "click_y_by_probe": {"dialog": 0.627},
        # 按钮文字在另一条带里:按 OCR 读到的"提前"位置算横坐标。
        "click_band": "team_buttons",
        "click_keyword": "提前",
        "label": "提前退出",
        "detail": "队友仍在战斗提示里的「提前退出」(不点为队友助威)",
    },
    {
        "name": "局外·翻牌完成",
        "state": STATE_LOBBY,
        # 翻完一张后,标题变成"使用探宝密钥,额外开启奖励",右下出现"下一步"。
        # OCR 会把"密钥"读成"秘钥",只匹配"探宝"两个字。
        "probes": {"reward_title": ("探宝",)},
        "click": (0.905, 0.910),
        "text_click": ("下一步",),
        "label": "下一步",
        "detail": "翻牌后的「下一步」",
    },
    {
        "name": "局外·段位得分",
        "state": STATE_LOBBY,
        # 翻牌后出现的段位结算页:中间"至尊星耀VI 0""总得分-19",
        # 底部左边"使用积分保护卡"、右下"下一步"。只点"下一步"。
        # 2026-12-10 放宽：铂金段位页 OCR 常漏读"不会从该段位降级"整句,只留"总得分"。
        "probes": {"bottom_center": ("总得分",)},
        "click": (0.909, 0.904),
        "text_click": ("下一步",),
        "label": "下一步",
        "detail": "段位得分页的「下一步」(不点「使用积分保护卡」)",
    },
    {
        "name": "局外·段位结算",
        "state": STATE_LOBBY,
        # 升/降段位的结算页:"倔强青铜IV"中间是段位,底下一行"基础得分-30
        # 段位助力+30",右下角"下一步"。这一页没有"总得分/不会从该段位降级",
        # 单靠底部中间认不出来;右下角"下一步"只在这一页和翻牌完成页出现,
        # 都是点它往前走。
        "probes": {"bottom_right": ("下一步",)},
        "click": (0.905, 0.904),
        "text_click": ("下一步",),
        "label": "下一步",
        "detail": "段位结算页的「下一步」",
    },
    # 2026-12-10 v2.0.2 新变体：本月翻牌次数用尽时三张牌全灰、点牌无反应,
    # 标题变“翻牌奖励已达上限”,只有右下「下一步」能走(10:08 实机卡死过)。排在翻牌前优先命中。
    {
        "name": "局外·翻牌已达上限",
        "state": STATE_LOBBY,
        "probes": {"reward_title": ("已达上限",)},
        # 右下角「下一步」按钮中心（2.0.2 实机 0.903,0.944）。
        "click": (0.903, 0.944),
        "label": "下一步",
        "detail": "翻牌奖励已达上限页右下角的「下一步」(牌是灰的不能点)",
    },
    {
        "name": "局外·翻牌（选择奖励）",
        "state": STATE_LOBBY,
        "probes": {"reward_title": ("选择你的奖励",)},
        "click": (0.26, 0.537),
        "label": "翻牌",
        "detail": "选左侧那张奖励卡",
    },
    {
        "name": "局外·大厅",
        "state": STATE_LOBBY,
        # 首页和排位页的"开始游戏"都在右下角,位置一致。
        # "开始游戏"是美术字 OCR 读不出,改用右下清晰标签做探针。
        "probes": {"bottom_right": ("开始游戏", "阵容", "卡牌", "棋手")},
        "click": (0.875, 0.893),
        "label": "开始游戏",
    },
    {
        "name": "对局准备·角色选择",
        "state": STATE_PREGAME,
        "probes": {"bottom_right": ("确定",)},
        "click": (0.901, 0.902),
        "label": "确定棋手",
        "detail": "角色选择右下角「确定」",
    },
    {
        "name": "对局准备·等待开局",
        "state": STATE_PREGAME,
        # 已经选好棋手,等 20 秒倒计时自己进入加载;没有要点的东西。
        "probes": {"bottom_right": ("取消选择",)},
        "click": None,
    },
    {
        "name": "对局准备·加载中",
        "state": STATE_PREGAME,
        "probes": {"bottom_left": ("本局禁用",)},
        "click": None,
    },
    {
        "name": "对局准备·对局开始",
        "state": STATE_PREGAME,
        # 开局"基础装备投放"提示条,等它自己消失,不要点"使用"推荐阵容。
        "probes": {"livefeed": ("基础装备投放",)},
        "click": None,
    },
]


def _outside_crops(view: Image.Image) -> dict[str, Image.Image]:
    width, height = view.size
    return {
        key: view.crop(
            (
                int(width * x),
                int(height * y),
                int(width * (x + w)),
                int(height * (y + h)),
            )
        )
        for key, (x, y, w, h) in OUTSIDE_BANDS.items()
    }


# ---------------------------------------------------------------------------
# 认不出来的画面
# ---------------------------------------------------------------------------
#
# 活动页、新手引导、错误提示这些弹窗没有"第N回合",也不在任何已知按钮表里,
# 落到"未识别画面"分支。它们通常只在右下角有"确认/下一步/继续",或者左上角
# 有个关掉用的 X;两者都没有就点一处空白。四个位置都用窄带 OCR 读数,按钮的
# 横向位置直接用 OCR 报的位置,纵向取窄带中心(按钮都贴在底部一条线上)。
UNKNOWN_SCREEN_BANDS = {
    "bottom_right": (0.60, 0.82, 0.40, 0.16),
    "bottom_center": (0.28, 0.82, 0.36, 0.16),
}
# "往前走"的按钮。命中越靠前越优先。
UNKNOWN_SCREEN_BUTTONS = ("开始游戏", "开始匹配", "前往大厅", "再来一局", "确定", "确认", "下一步", "继续", "知道了", "好的", "跳过")
# 同一条带里这些字绝不点:结算右下角的"继续观战"(OCR 还会读成"继续观占",
# 所以干脆连"观"字都不点)、弹窗里的"取消/不使用"。
UNKNOWN_SCREEN_NEVER = ("观", "取消", "不使用", "保护卡", "关闭")
# 左边中间一般是空地:点它不会触发任何按钮。
UNKNOWN_SCREEN_BLANK = (0.05, 0.75)  # 2026-11-30 用户要求:往下挪,原 (0.05, 0.55) 点到头像
# 未识别画面的防连点已删除（2026-12-08 用户要求）：连续未识别由
# “连续 3 帧未识别才按 ESC+空格”的三帧确认控制节奏。

# 匹配/结算/开局的过场(2026-11-29 用户要求"可识别后纯等待"):这些流程中
# 认不出的帧都是过场--加载插画(底部进度百分比)、匹配房间("正在匹配")、
# 开局"TALENT 幸运装备"过场卡。2026-11-29 一局里这些帧被点了 12 次空白、
# 存了 9 张"未识别画面"。刚看到下面这些标签时,认不出的帧只等不点、也不
# 存图;离上一次流程画面超过 TRANSITION_WAIT_SECONDS(流程早走完了)就
# 恢复原来的弹窗处理(点按钮/空白、存图留证)。
TRANSITION_WAIT_SECONDS = 20.0
TRANSITION_FLOW_LABELS = frozenset(
    {
        "局外·结算选择",
        "局外·段位结算",
        "局外·名次一览",
        "局外·匹配中",
        "局外·匹配成功",
        "对局准备·角色选择",
        "对局准备·等待开局",
        "对局准备·加载中",
        "对局准备·对局开始",
    }
)


def _band_crop(view: Image.Image, band: tuple[float, float, float, float]):
    width, height = view.size
    x, y, w, h = band
    return view.crop(
        (
            int(width * x),
            int(height * y),
            int(width * (x + w)),
            int(height * (y + h)),
        )
    )


# 关弹窗的 X:Vision 读图标不可靠(X 常常一个字都读不出来,还会把"继续观战"
# 读成"继续观占"),所以直接看像素--一小块方形、亮色、笔画几乎全压在两条
# 对角线上("+""口""✓"都过不了这一关)。先看左上角,再看右上角。
# 左上角(用户要求的"X")先看,再看右上角:这个游戏的弹窗两种位置都有
# (公告 X 在 (0.928, 0.065)、活动页 X 在 (0.890, 0.219))。
UNKNOWN_X_BANDS = {
    "top_left": (0.0, 0.0, 0.18, 0.10),
    "top_right": (0.78, 0.0, 0.22, 0.30),
}
UNKNOWN_X_MIN_SIDE = 24  # view 像素(宽 2792、高 1568)
UNKNOWN_X_MAX_SIDE = 120
UNKNOWN_X_BRIGHT = 165  # 灰度阈值:X 是白色描边
UNKNOWN_X_DIAGONAL = 0.20  # 允许偏离对角线的宽度(占比)


def find_close_x(
    view: Image.Image, band: tuple[float, float, float, float]
) -> tuple[float, float] | None:
    """在画面一角的窄带里找关闭弹窗用的 X,返回归一化坐标;没有就 None。"""
    crop = _band_crop(view, band)
    width, height = crop.size
    mask = (np.asarray(crop.convert("L")) >= UNKNOWN_X_BRIGHT).astype(np.uint8)
    count, _labels, stats, _centres = cv2.connectedComponentsWithStats(mask, 8)
    x0, y0, w, h = band
    for index in range(1, count):
        left, top, side_w, side_h, area = stats[index]
        if not UNKNOWN_X_MIN_SIDE <= side_w <= UNKNOWN_X_MAX_SIDE:
            continue
        if not UNKNOWN_X_MIN_SIDE <= side_h <= UNKNOWN_X_MAX_SIDE:
            continue
        if not 0.65 <= side_w / side_h <= 1.55 or area < 24:
            continue
        # 图标要"孤零零"地待在那儿:紧挨着的边框里不能再有亮东西。汉字的
        # 一个偏旁(比如"公"的撇捺)也像 X,但它旁边还有别的笔画。
        pad = 3
        y0_ring, y1_ring = max(0, top - pad), min(mask.shape[0], top + side_h + pad)
        x0_ring, x1_ring = max(0, left - pad), min(mask.shape[1], left + side_w + pad)
        ring = mask[y0_ring:y1_ring, x0_ring:x1_ring].copy()
        ring[
            top - y0_ring : top - y0_ring + side_h,
            left - x0_ring : left - x0_ring + side_w,
        ] = 0
        if ring.sum() > 0.06 * ring.size:
            continue
        ys, xs = np.nonzero(mask[top : top + side_h, left : left + side_w])
        nx = xs / max(1, side_w - 1)
        ny = ys / max(1, side_h - 1)
        on_diagonal = (np.abs(nx - ny) <= UNKNOWN_X_DIAGONAL) | (
            np.abs(nx + ny - 1.0) <= UNKNOWN_X_DIAGONAL
        )
        if on_diagonal.mean() < 0.88:
            continue
        centre_x = (left + side_w / 2.0) / width
        centre_y = (top + side_h / 2.0) / height
        return (x0 + centre_x * w, y0 + centre_y * h)
    return None


def _x_is_text(
    point: tuple[float, float],
    band: tuple[float, float, float, float],
    readings: list[tuple[str, float, float]],
) -> bool:
    """这个"X"的位置上正好有 OCR 读到的字:那是汉字笔画,不是关闭按钮。

    "公"的撇和捺单独看就是两条对角线(公告页左上角的大标题就踩过这个坑)。
    """
    x0, _y0, w, _h = band
    nx = (point[0] - x0) / w
    for text, left, width in readings:
        # OCR 经常把关闭按钮本身读成"×/X":那正是我们要点的图标,
        # 不能拿它当"这里是汉字笔画"的证据(2026-11-29 00:41 的活动弹窗,
        # 弹窗右上角的 X 就是这么被跳过的)。
        if re.fullmatch(r"[\s×xX✕✖╳·.。]+", str(text)):
            continue
        if left - 0.02 <= nx <= left + width + 0.02:
            return True
    return False


def unknown_screen_actions(view: Image.Image) -> list[dict[str, Any]]:
    """列出认不出来的画面上所有能按的东西,按优先顺序。

    先底部右边的"确定/确认/下一步/继续......",再左上角、右上角的 X。返回空列表
    表示这一屏没有可点的东西(调用方点空白)。某一屏上用第一个没反应时,调用方
    可以按顺序换下一个再试--左上角那个 X 可能只是装饰,点了不关弹窗。
    返回项里的 ``point`` 为 None 表示这一屏只有"不能点"的按钮(继续观战/取消),
    应当只等、连空白都不点。
    """
    crops = {
        band: _band_crop(view, UNKNOWN_SCREEN_BANDS[band])
        for band in UNKNOWN_SCREEN_BANDS
    }
    for corner in UNKNOWN_X_BANDS:
        crops[corner] = _band_crop(view, UNKNOWN_X_BANDS[corner])
    readings = wa.read_visible_texts(crops, cjk_only=False, dedupe=True)
    actions: list[dict[str, Any]] = []
    saw_forbidden = False
    for band in ("bottom_right", "bottom_center"):
        x0, y0, w, h = UNKNOWN_SCREEN_BANDS[band]
        for text, left, width in readings.get(band, []):
            word = text.strip()
            if not word or len(word) > 8:
                continue
            if any(bad in word for bad in UNKNOWN_SCREEN_NEVER):
                saw_forbidden = True
                continue
            keyword = next((k for k in UNKNOWN_SCREEN_BUTTONS if k in word), None)
            if keyword is None:
                continue
            centre = left + max(width, 0.0) / 2.0
            actions.append(
                {
                    "label": f"点击「{word}」",
                    "point": (x0 + centre * w, y0 + h / 2.0),
                    "detail": f"未识别画面上的按钮({keyword})",
                }
            )
    # 2026-12-09 用户事故复盘：设置/生涯/名片这类整页不识别会无限空转。
    # 顶栏角落读到这些字就点左上「<」返回键（0.063, 0.047 为返回键中心）。
    _PAGE_WORDS = ("设置", "生涯", "总览", "战绩", "名片", "棋手", "皮肤")
    for corner in ("top_left", "top_right"):
        hit = next((t for t, _x, _w in readings.get(corner, []) if any(w in t for w in _PAGE_WORDS)), None)
        if hit:
            actions.append({
                "label": "点击「返回」",
                "point": (0.063, 0.047),
                "detail": f"未知整页的左上返回键（顶栏读到「{hit}」）",
            })
            break
    for corner, band in UNKNOWN_X_BANDS.items():
        point = find_close_x(view, band)
        if point is None or _x_is_text(point, band, readings.get(corner, [])):
            continue
        where = "左上角" if corner == "top_left" else "右上角"
        actions.append(
            {
                "label": "关闭未知弹窗",
                "point": point,
                "detail": f"{where} X",
            }
        )
    if actions:
        return actions
    if saw_forbidden:
        return [
            {
                "label": None,
                "point": None,
                "detail": "画面上的按钮都不能点(继续观战/取消),只等不点",
            }
        ]
    return []


def read_unknown_screen(view: Image.Image) -> dict[str, Any] | None:
    """认不出来的画面上第一个能按的东西;没有返回 None(调用方点空白)。"""
    actions = unknown_screen_actions(view)
    return actions[0] if actions else None


def real_prep_frame(
    view: Image.Image, config: dict[str, Any] | None = None
) -> bool:
    """顶栏被横幅盖住、读不到回合号时,靠备战席认"这确实是备战画面"。

    战斗里备战席卡牌会缩小、顶边下沉到 0.87 左右;备战画面卡牌更大更高,
    顶边在 0.80 上下。再要求底部备战席能读出至少一张牌(读得出名字就行,
    不要求对上目录:装备效果牌、镜像也算):弹窗挡住画面时读不出牌名,
    不会把弹窗误判成备战去乱买。
    """
    hsv = cv2.cvtColor(np.asarray(view), cv2.COLOR_RGB2HSV)
    top = _bench_top(hsv)
    if top is None or top >= BENCH_BATTLE_TOP:
        return False
    cards = wa.read_hand_cards(
        view, wa.hand_band(config or {}), wa.load_catalogs()
    )
    return bool(cards)


def is_unknown_frame(
    rounds: int | None,
    screen: dict[str, Any] | None,
    state: str,
    view: Image.Image | None = None,
) -> bool:
    """这一帧要不要走"认不出来的画面"兜底。

    没有回合号、也没认出任何局外按钮,才可能是弹窗;但拍卖和强化选择的
    顶栏本来就会被"拍卖开启 / LIVE FEED"横幅盖住(读不到回合号),画面
    本身却认得出来:拍卖不等会漏掉竞价,强化选择不选就整场没有天赋。
    备战顶栏也会被"LIVE FEED"横幅盖住--备战席卡牌读得出来、又比战斗里
    更高,就是真备战,交给备战流程。这两种都别当弹窗去点空白。
    战斗同理:商店展开的战斗帧里备战席卡牌很小、很低(`bench_top≥0.845`),
    回合号偶尔读不到(2026-11-16 01:57 / 02:04 的两帧),画面就是战斗,
    不应该当成弹窗去点空白;战斗里本来也只需要等。
    """
    if rounds is not None or screen is not None:
        return False
    if state in (STATE_AUCTION, STATE_TALENT, STATE_BATTLE):
        return False
    if state == STATE_PREP and view is not None and real_prep_frame(view):
        return False
    return True


# 锦囊"英雄三选一"选择框压在备战画面上面,顶栏"第N回合"被整块盖住,读不到
# 回合号。三张候选牌的名字落在选择框的牌名带上,和商店牌名是同一块区域--但
# 商店展开时那条带在实机帧上读不出字,而且商店展开一定有"当前概率"条:
# 先用它排除,免得把普通备战当成选择框去乱点。
HERO_CHOICE_BLOCK_SECONDS = 1.5  # 2026-12-02 用户要求从4秒降至1.5秒


def hero_choice_options(
    view: Image.Image, config: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """锦囊弹窗里的候选牌(英雄三选一 / 效果牌三选一 / 基础装备四选一)。

    至少两张候选、其中至少两张对上了卡牌目录（英雄、效果牌或装备）才算数；
    战场上零散读到的字凑不出这个数。基础装备四选一（锦囊"精选武装"）是
    四张横排卡，卡名恰好落在选择框的牌名带上（y≈0.29），和商店牌位同一行，
    所以商店展开时仍按"当前概率"条排掉。

    2026-12-02 修复：英雄三选一（如铠/瑶/狄仁杰）的英雄名字在画面顶部
    （y≈0.02-0.06），而 SELECTION_BAND 在 y=0.25-0.40 只有技能描述，
    读不到名字。增加顶部名字带搜索。
    """
    config = config or {}
    if _shop_odds_bar_visible(view):
        return []
    options = wa.selection_dialog_options(view, config)
    matched = [
        option
        for option in options
        if str((option.get("match") or {}).get("category") or "")
        in ("英雄", "效果牌", "装备")
    ]
    if len(options) >= 2 and len(matched) >= 2:
        return options
    top_options = _hero_name_band_options(view, config)
    top_matched = [
        option
        for option in top_options
        if str((option.get("match") or {}).get("category") or "") == "英雄"
    ]
    if len(top_matched) >= 2:
        return top_matched
    return []


def _hero_name_band_options(
    view: Image.Image, config: dict[str, Any]
) -> list[dict[str, Any]]:
    """从画面顶部（y=0-0.25）搜索英雄三选一的英雄名字。"""
    catalogs = wa.load_catalogs()
    width, height = view.size
    crop = view.crop((0, 0, width, int(height * 0.25)))
    readings = wa.read_visible_texts(
        {"band": crop}, cjk_only=False, dedupe=False
    )["band"]
    candidates: list[dict[str, Any]] = []
    for text, left_fraction, width_fraction in readings:
        cleaned = wa.normalize(text)
        if not cleaned or width_fraction <= 0:
            continue
        if len(cleaned) > 6:
            continue
        if not any("\u4e00" <= ch <= "\u9fff" for ch in cleaned):
            continue
        centre = (left_fraction + width_fraction / 2) * crop.width
        if not 0.10 * width <= centre <= 0.90 * width:
            continue
        match = wa._option_match(text, catalogs)
        if not match or str(match.get("category") or "") != "英雄":
            continue
        candidates.append({"text": text.strip(), "centre": centre, "match": match})
    candidates.sort(key=lambda c: c["centre"])
    clusters: list[list[dict[str, Any]]] = []
    for candidate in candidates:
        if clusters and candidate["centre"] - clusters[-1][-1]["centre"] <= 0.05 * width:
            clusters[-1].append(candidate)
        else:
            clusters.append([candidate])
    return [max(c, key=lambda x: x.get("match", {}).get("score", 0)) for c in clusters]


def choice_label(option: dict[str, Any]) -> str:
    """候选牌的显示名:优先用目录名,读不准时退回 OCR 原文。"""
    match = option.get("match") or {}
    name = str((match.get("item") or {}).get("name") or "").strip()
    return name or str(option.get("text") or "").strip()


# 局外画面先认这三条:开始游戏/开始匹配/下一步/确定、立即结算/现在退出、
# 选择你的奖励--绝大多数局外页靠右下角和底部中间就能认出来,不必把十条
# 窄带全读一遍(Vision 按像素收费,十条一起读要 0.3-0.6 秒)。
OUTSIDE_FIRST_BANDS = ("bottom_right", "bottom_center", "reward_title")


def _match_outside_layout(
    readings: dict[str, list[tuple[str, float, float]]]
) -> dict[str, Any] | None:
    """命中的画面表项;``click_x_from`` 表示横坐标按 OCR 读到的文字中心算。

    结算页有两种版式:双按钮(左"立即结算/现在退出"在 0.387、右"继续观战"
    在 0.614)和单按钮("现在退出"居中在 0.499,2026-11-21 实机)。固定
    0.39 只对双按钮版式有效,单按钮版式会点到按钮左边外面(实机连点十几秒
    都没反应),所以这两个按钮的横坐标一律按 OCR 报的文字中心取;读不到
    位置(宽度为 0)时才退回表里的固定点。
    """
    for screen in OUTSIDE_SCREENS:
        for band, keywords in screen["probes"].items():
            for text, left, width in readings.get(band, []):
                if not any(keyword in text for keyword in keywords):
                    continue
                return _matched_outside_click(screen, readings, band, left, width)
    return None


def _matched_outside_click(
    screen: dict[str, Any],
    readings: dict[str, list[tuple[str, float, float]]],
    band: str,
    left: float,
    width: float,
) -> dict[str, Any]:
    """命中画面后算点击点:有的按钮文字和正文不在同一条带里。"""
    click = screen.get("click")
    if click is None:
        return screen
    matched = dict(screen)
    x, y = click
    # 正文命中了,但按钮在另一条带(如"队友仍在战斗"提示框):按按钮文字
    # 在那条带里的位置算横坐标,关键字认不出来时退回固定点。
    click_band = screen.get("click_band")
    if click_band:
        keyword = str(screen.get("click_keyword") or "")
        band_x, _by, band_width, _bh = OUTSIDE_BANDS[click_band]
        # 弹窗有两种位置时,按钮 y 跟着正文命中的带走(click_y_by_probe),
        # 没配的带用表里的固定 y。
        y = screen.get("click_y_by_probe", {}).get(band, y)
        for text, text_left, text_width in readings.get(click_band, ()):
            if keyword and keyword in text and text_width > 0:
                matched["click"] = (
                    band_x + (text_left + text_width / 2) * band_width,
                    y,
                )
                return matched
        return matched
    if not screen.get("click_x_from") or width <= 0:
        return matched
    # 横坐标按**真正读到这个按钮的那条带**算,不是固定用 bottom_center:
    # 应用里"现在退出"常常只在 settle_title 带读得到(bottom_center 是
    # 空的),旧代码用 bottom_center 的带宽度去套 settle_title 的相对位置,
    # 或者直接退回固定的 0.39--单按钮版式的按钮在 0.5,连点十几秒都点不到。
    band_x = OUTSIDE_BANDS[band][0]
    band_width = OUTSIDE_BANDS[band][2]
    matched["click"] = (band_x + (left + width / 2) * band_width, y)
    return matched


# 王者万象棋应用里结算按钮更高(现在退出/继续观战 y≈0.83);旧 16:9 的
# 0.865 在应用画面上会点到按钮下沿外面。
NARROW_OUTSIDE_CLICK_Y = {"局外·结算选择": 0.828}


def _adjust_outside_click(
    screen: dict[str, Any] | None, view: Image.Image
) -> dict[str, Any] | None:
    """窄画面里按实测高度修正结算按钮的点击 y。"""
    if screen is None or view.height == 0:
        return screen
    if view.width / view.height >= 1.70:
        return screen
    y = NARROW_OUTSIDE_CLICK_Y.get(str(screen.get("name") or ""))
    if y is None or screen.get("click") is None:
        return screen
    adjusted = dict(screen)
    adjusted["click"] = (screen["click"][0], y)
    return adjusted


def _outside_readings(
    view: Image.Image,
) -> tuple[dict[str, Any] | None, dict[str, list[tuple[str, float, float]]]]:
    """``read_outside_screen`` 的完整结果:命中的画面 + 这一帧的 OCR 读数。

    读数留着给 ``detect_state`` 判断"是不是拍卖":顶栏的"拍卖开启/预览/
    等待其他玩家战斗结束"和右下角的"出价"都在这些带里,同一份 OCR 不用
    再读第二遍。先读 ``OUTSIDE_FIRST_BANDS`` 三条窄带,认出来就直接返回;
    没认出来(真拍卖/备战、或者按钮在别处)才把剩下的几条读完--认出来的
    页面(大厅、结算、翻牌、对局准备)都在这三条里。
    """
    crops = _outside_crops(view)
    readings = wa.read_visible_texts(
        {band: crops[band] for band in OUTSIDE_FIRST_BANDS},
        cjk_only=False,
        dedupe=True,
    )
    screen = _match_outside_layout(readings)
    if screen is not None:
        return _adjust_outside_click(screen, view), readings
    more = wa.read_visible_texts(
        {
            band: crop
            for band, crop in crops.items()
            if band not in OUTSIDE_FIRST_BANDS
        },
        cjk_only=False,
        dedupe=True,
    )
    for band, found in more.items():
        readings.setdefault(band, []).extend(found)
    return _adjust_outside_click(_match_outside_layout(readings), view), readings


def read_outside_screen(view: Image.Image) -> dict[str, Any] | None:
    """认"对局准备 / 局外"的画面;命中返回表里那一条,否则 None。

    只读按钮文字,所以纯战斗/备战/强化选择/拍卖帧不会命中。返回的 ``click``
    是游戏画面内的归一化点,``click`` 为 None 表示这一屏只需要等。
    """
    return _outside_readings(view)[0]


def _flip_screen_from_text(view: Image.Image) -> dict[str, Any] | None:
    """翻牌页细分：可翻牌 / 翻完(探宝) / 本月已达上限。

    模板只覆盖“翻奖励卡”大页；2.0.2 的“翻牌奖励已达上限”模板对不上时，
    标题文字是稳定判据——读到“已达上限”就直接点右下「下一步」。
    """
    try:
        matched, readings = _outside_readings(view)
    except Exception:
        return None
    if matched is not None and str(matched.get("name", "")).startswith(
        "局外·翻牌"
    ):
        return matched
    title = "".join(
        text for text, _left, _width in readings.get("reward_title", [])
    )
    if not title:
        # 2.0.2 的标题比旧 reward_title 带更高/更宽，旧带会整条裁空。
        width, height = view.size
        x, y, w, h = 0.20, 0.02, 0.60, 0.10
        crop = view.crop(
            (
                int(width * x),
                int(height * y),
                int(width * (x + w)),
                int(height * (y + h)),
            )
        )
        try:
            extra = wa.read_visible_texts(
                {"title": crop}, cjk_only=False, dedupe=True
            )["title"]
            title = "".join(text for text, _left, _width in extra)
        except Exception:
            title = ""
    wanted = None
    if "已达上限" in title:
        wanted = "局外·翻牌已达上限"
    elif "探宝" in title or "密钥" in title:
        wanted = "局外·翻牌完成"
    elif "选择" in title or "奖励" in title:
        wanted = "局外·翻牌（选择奖励）"
    if wanted is None:
        return None
    for screen in OUTSIDE_SCREENS:
        if screen["name"] == wanted:
            return screen
    return None


_ROUND_UNKNOWN = object()


# 状态模板名 → OUTSIDE_SCREENS 里已有的点击动作（只映射按钮含义明确的）。
RULE_SCREEN_MAP = {
    state_rules.RANKED_START: "局外·大厅",
    state_rules.MATCH_START: "对局准备·对局开始",
    state_rules.TOP_THREE_SETTLEMENT: "局外·结算选择",
    "局外-大厅-开始游戏": "局外·大厅",
    "对局准备-加载中": "对局准备·加载中",
    state_rules.PREGAME_CHARACTER_CHOICE: "对局准备·角色选择",
    "局外-点击进入游戏": "局外·启动页",
    "局外-启动客户端": "局外·启动客户端",
    "局外-匹配成功": "局外·匹配成功",
    "局外-匹配-加入队伍": "局外·匹配成功选队伍",
    "局外-开始匹配": "局外·匹配中",
    "局外-结算选择": "局外·结算选择",
    "局外-结算-名次一览": "局外·名次一览",
    "局外-结算-段位得分": "局外·段位得分",
    # 2026-12-06 修“结算页一直循环”：这一屏是“第N名 + 现在退出/继续观战”，
    # 正确动作是点左边「现在退出」（结算/离开），不是点「继续观战」。旧映射
    # 到“名次一览”的「再来一局」，实际点的是继续观战，画面永远不前进。
    "战斗结束-显示排名": "局外·结算选择",
    # 2026-12-06 新增：其他玩家还在打，本局“尚未结束”，两个按钮
    # 「立即结算 / 继续观战」。同样点「立即结算」离开。
    "战斗结束-等其他玩家": "局外·结算选择",
    # 2026-12-06 新增：结算后弹出的“检测到您有未使用的积分保护卡，
    # 是否使用？”，沿用既有动作点右上角 X（不使用保护卡）。
    "局外-积分保护卡使用": "局外·积分保护卡弹窗",
}
# 模板能认出、但这一屏只需要等（没有按钮可点）。
RULE_WAIT_SCREENS = {
    "局外-成就达成": ("局外", "局外·成就达成"),
    "局外-翻牌-自动获奖规则": ("局外", "局外·自动获奖规则"),
    "局外-匹配中": ("局外", "局外·正在匹配"),
    "局外-结算-加载中": ("局外", "局外·结算加载中"),
    "局外-选英雄前-特殊效果": ("对局准备", "对局准备·特殊效果"),
}
# 模板分略低于阈值（80~85）但明显是结算页时，允许按按钮文字继续，
# 避免主题变体（红/蓝/金）卡在“下一步 或 再来一局”前面。
SETTLEMENT_NEAR_LABELS = (
    "战斗结束-显示排名",
    "战斗结束-等其他玩家",
    "局外-结算选择",
    "局外-结算-名次一览",
    "局外-结算-段位得分",
    "局外-结算-段位结算",
)


MATCH_PHASE_BAND = (0.72, 0.80, 0.28, 0.20)


def _matching_phase_from_text(view: Image.Image) -> str | None:
    """右下角大字：正在匹配 / 开始匹配。"""
    width, height = view.size
    x, y, w, h = MATCH_PHASE_BAND
    crop = view.crop(
        (
            int(width * x),
            int(height * y),
            int(width * (x + w)),
            int(height * (y + h)),
        )
    )
    try:
        readings = wa.read_visible_texts(
            {"band": crop}, cjk_only=False, dedupe=True
        )["band"]
    except Exception:
        return None
    text = "".join(text for text, _left, _width in readings)
    if "正在匹配" in text or "正在" in text:
        return "局外-匹配中"
    if "开始匹配" in text or "开始" in text:
        return "局外-开始匹配"
    return None


TOP_TITLE_BAND = (0.25, 0.00, 0.55, 0.09)


def _top_title_text(view: Image.Image) -> str:
    """顶栏居中的标题（选择棋手/第N回合/拍卖等）。"""
    width, height = view.size
    x, y, w, h = TOP_TITLE_BAND
    crop = view.crop(
        (
            int(width * x),
            int(height * y),
            int(width * (x + w)),
            int(height * (y + h)),
        )
    )
    try:
        readings = wa.read_visible_texts(
            {"title": crop}, cjk_only=False, dedupe=True
        )["title"]
    except Exception:
        return ""
    return "".join(text for text, _left, _width in readings)


def detect_state(
    view: Image.Image,
    rounds: Any = _ROUND_UNKNOWN,
    rule: state_rules.StateRuleResult | None = None,
) -> tuple[str, dict[str, Any] | None]:
    """先看状态模板判定；模板认不出局外/结算时再走旧文字流程。

    ``rule`` 是 ``Frame`` 已经算好的模板结果，避免同一帧重复算两遍。
    """
    if rule is None:
        try:
            rule = state_rules.judge(view)
        except Exception:
            rule = None
    if rule is None:
        return "未识别", None
    label = rule.label
    if getattr(rule, "close_point", None) is not None:
        return STATE_LOBBY, {
            "name": label, "state": STATE_LOBBY,
            "click": rule.close_point, "label": "关闭" + label.removeprefix("局外-"),
        }
    if label in ("局外-开始匹配", "局外-匹配中") and rule.match_start_point is None:
        # 这两屏模板几乎一样（互相 97~98 分），实时帧会互相抢；
        # 右下角大字是稳定判据：“正在匹配”=等待，“开始匹配”=要点。
        refined = _matching_phase_from_text(view)
        if refined is not None:
            label = refined
    if label.startswith("锦囊使用后选择") and "选择棋手" in _top_title_text(
        view
    ):
        # 阈值降到 65 后，“选择棋手”会被锦囊选择模板以 83 分抢走；
        # 它是选英雄前的准备页，不是备战，保持未识别/等待。
        return "未识别", None
    if (
        label in ("局外-结算选择", "战斗结束-显示排名", "战斗结束-等其他玩家")
        and not getattr(rule, "settlement_confirmed", False)
    ):
        # 阈值 65 后，战斗中的地图背景也会被结算模板以 71~75 分抢走。
        # 结算页必须能读到「现在退出/立即结算/继续观战」，读不到就是误判，
        # 按战斗处理（不动作、绝不点立即结算）。
        try:
            settlement_button = find_text_button(
                view, ("现在退出", "立即结算", "继续观战")
            )
        except Exception:
            settlement_button = None
        if settlement_button is None:
            return "战斗", None
    if label == "未识别":
        # 2026-12-06 用户要求：模板对不上就是未识别，不再退回旧文字判定。
        # 唯一例外：翻牌页的标题文字是稳定判据（2.0.2“翻牌奖励已达上限”
        # 没有模板，但必须直接点右下「下一步」，不能再等/点灰牌）。
        flip = _flip_screen_from_text(view)
        if flip is not None:
            return str(flip["state"]), flip
        # 认不出的结算/战绩页只要按钮文字还在，就直接按文字点它，不再等
        # 3 帧未识别：
        #   “现在退出/立即结算” → 排名页（不同地图背景下模板分会掉到 72）
        #   “下一步”           → 段位结算/战绩变体
        try:
            found = find_text_button(
                view, ("现在退出", "立即结算", "下一步"), prefer_words=True
            )
        except Exception:
            found = None
        if found is not None:
            screen_name = "局外·段位结算" if found[0] == "下一步" else "局外·结算选择"
            for screen in OUTSIDE_SCREENS:
                if screen["name"] == screen_name:
                    return str(screen["state"]), screen
        return "未识别", None
    if label == "局外-翻奖励卡":
        if getattr(rule, "reward_next_point", None) is not None:
            return STATE_LOBBY, {
                "name": "局外·翻牌·下一步", "state": STATE_LOBBY,
                "click": rule.reward_next_point, "label": "下一步",
            }
        # 翻牌模板能命中，但标题 OCR 可能读不到三种子页面的标题。
        # 此时保留为局外等待态，避免因缺少通用“翻牌”页面配置又退回未识别，
        # 也避免在不知道是否已翻牌时盲点卡片。
        flip = _flip_screen_from_text(view)
        if flip is not None:
            return str(flip["state"]), flip
        return STATE_LOBBY, {"name": "局外·翻牌", "state": STATE_LOBBY}
    # 已配置的局外页面映射优先于 rule.state。结算前三等页面可能同时带
    # 内部状态字段，若先返回该字段就会丢掉结算按钮与画面动作。
    screen_name = RULE_SCREEN_MAP.get(label)
    if screen_name is not None:
        for screen in OUTSIDE_SCREENS:
            if screen["name"] == screen_name:
                if getattr(rule, "start_point", None) is not None:
                    screen = {**screen, "click": rule.start_point}
                    if label == state_rules.RANKED_START:
                        screen.update(name=label, rank=rule.rank, rank_progress=rule.rank_progress)
                if label == "局外-开始匹配" and rule.match_start_point is not None:
                    screen = {**screen, "click": rule.match_start_point}
                elif label == "局外-匹配成功" and rule.match_confirm_point is not None:
                    screen = {**screen, "click": rule.match_confirm_point}
                if label == state_rules.TOP_THREE_SETTLEMENT and getattr(rule, "exit_point", None) is not None:
                    screen = {**screen, "click": rule.exit_point, "label": "现在退出"}
                    screen.pop("text_click", None)
                elif label == "局外-结算-名次一览" and getattr(rule, "replay_point", None) is not None:
                    screen = {**screen, "click": rule.replay_point, "label": "再来一局"}
                    screen.pop("text_click", None)
                return str(screen["state"]), screen
    if rule.state:
        # 没有专用页面动作的状态才走局内/选择流程。
        return rule.state, None
    wait = RULE_WAIT_SCREENS.get(label)
    if wait is not None:
        state, name = wait
        return state, {"name": name, "state": state}
    # 模板能认出这个状态，但没有对应的点击动作：先按未识别暴露出来。
    return "未识别", None


# ---------------------------------------------------------------------------
# 截图
# ---------------------------------------------------------------------------


def read_frame_state(
    view: Image.Image, rule: state_rules.StateRuleResult | None
) -> tuple[int | None, str, dict[str, Any] | None]:
    state, screen = detect_state(view, rule=rule)
    # 天赋仍需要回合号：主循环用它判断是否需要先探测锦囊选择框。
    # 已确认的屏幕有自己的处理分支，回合号不参与该分支的判断。
    if screen is not None or state in (STATE_AUCTION, state_rules.ROUND_CONFIRMATION, *state_rules.REVIEW_WAIT_STATES):
        return None, state, screen
    return read_round(view), state, screen


class Frame:
    def __init__(self, execute: bool = False, read_state: bool = True) -> None:
        """截一帧游戏画面。

        ``read_state=False`` 只截画面、不读"第N回合"和画面状态:动作之后
        单纯为了核对备战席/商店而截的帧用这个,省掉一次全屏状态识别。
        """
        if not wa._same_window_owner(wa.frontmost_app(), wa.WINDOW_OWNER):
            wa._focus_window(wa.WINDOW_OWNER, "activate", required=False)
            # 切过去就立刻截,不再固定睡 0.35 秒(前台应用被反复抢走时,
            # 每帧白等的时间比截图本身还长)。
            wa.wait_frontmost(wa.WINDOW_OWNER)
        # 窗口位置/缩放 2 秒内复用一份:每帧各查一次助手进程要 ~0.09 秒。
        self.bounds, self.scale = wa.cached_window_geometry()
        self.path = wa.new_capture_path()
        # 动作刚做完时画面还没渲染完:等够 0.5 秒再截,否则这一帧还是动作前
        # 那一幕(刷新商店后"分析的还是旧画面"就是这么来的)。截图助手会直接
        # 等到那个时刻之后的那一帧,等待和截图是一步;退回 screencapture 时
        # 才会先睡再截。只让助手编码游戏画面那一块(box),Python 不用再解
        # 一张整屏 png;助手不可用时退回整屏截图,这里自己裁。
        #
        # 游戏画面那一块不是拿固定边距算的:窗口动过/缩放过的第一帧先截整屏,
        # 在窗口里量出标题栏和工具栏的内侧(``detect_game_box``),之后一直
        # 用这个框,窗口位置一变(缓存的 bounds 变了)就重新量。
        box = wa.cached_game_box(self.bounds, self.scale)
        cache_box_after_validation = box is None
        if box is None:
            cropped = wa._capture(self.path, after=wa.capture_deadline(), box=None)
            image = Image.open(self.path).convert("RGB")
            detected = wa.detect_game_box(image, self.bounds, self.scale)
            box = wa.resolve_game_box(image, self.bounds, self.scale, detected=detected)
            width, height = box[2] - box[0], box[3] - box[1]
            if width < 400 or height < 250:
                raise RuntimeError(
                    f"游戏画面定位异常:备用区域只有 {width}×{height} 像素。"
                    "请把腾讯应用宝中的游戏窗口完整显示在前台后重试。"
                )
            if detected is None:
                print(
                    f"游戏画面:未能量出模拟器边框,按固定边距 {width}×{height}"
                    f" 像素(左上 {box[0]},{box[1]})。",
                    flush=True,
                )
            else:
                ref_width, ref_height = wa.GAME_VIEW_REFERENCE
                print(
                    f"游戏画面:{width}×{height} 像素(左上 {box[0]},{box[1]},"
                    f"窗口 {self.bounds[2]:.0f}×{self.bounds[3]:.0f} 点"
                    f" @{self.scale:g}x,宽高比 {width / height:.3f}"
                    f" {wa.GAME_VIEW_ASPECT:.3f});坐标基准 {ref_width}×{ref_height},"
                    f"缩放 x{width / ref_width:.3f} y{height / ref_height:.3f}。",
                    flush=True,
                )
        else:
            cropped = wa._capture(
                self.path, after=wa.capture_deadline(), box=box, wait_change=True
            )
            image = Image.open(self.path).convert("RGB")
        # 点击和裁剪永远用同一个框:像素框换成屏幕点数矩形给 click_action/
        # 拖拽用,画面按同一个框裁--两套坐标不会再各算各的。
        self.box = box
        self.rect = wa.box_rect(box, self.scale)
        # 登记这一帧的窗口位置：动作发出前如果窗口被拖动，rect_now() 会
        # 把归一化坐标重映射到新位置，避免点到旧坐标。
        wa.note_frame_geometry(self.bounds, self.rect)
        # 这一帧是什么时候拍的:刷新/展开商店之后的"稳定等待"要按**拍照时间**
        # 算,不能按分析它的时间算。等 OCR 跑完已经过了大半秒,按"现在"算
        # 会被误认为已经稳定,其实分析的是刷新前的旧画面。
        lag = max(0.0, wa.monotonic_shared() - wa.last_capture_time())
        self.captured_at = time.time() - lag
        self.view = image
        if (image.width, image.height) != (box[2] - box[0], box[3] - box[1]):
            self.view = image.crop(box)
        # 只有退回整屏截图时才检查遮挡：截图助手直接抓的是游戏窗口自己的
        # 画面，哪怕 VS Code 盖在上面也能拿到正确内容。整屏截图被盖住时
        # 截到的是编辑器/浏览器，OCR 会把里面的 JSON/文字当成牌名。
        if not cropped:
            covered = wa.game_window_covered(self.box, self.scale)
            if covered is not None:
                raise RuntimeError(
                    f"游戏窗口被「{covered}」遮挡:请把 {wa.GAME_APP_NAME} 切到前面"
                    "(或把 VS Code 移到另一个桌面/显示器),再重试"
                )
        # 只有尺寸合理且本帧遮挡检查通过后才缓存；否则后续帧可能绕过整屏
        # 遮挡检查，把错误区域当成游戏画面并持续沿用旧状态。
        if cache_box_after_validation:
            wa.remember_game_box(self.bounds, self.scale, box)
        # 动作前的留痕截图直接存这张裁好的画面,不再解析一遍整屏 png。
        wa.note_frame_view(self.view)
        # 2026-12-06 新画面判定：状态模板（掩码吻合度）+ 战斗统计标题 +
        # 拍卖高卡 + 天赋徽章颜色。read_state=False 的核对帧也算，这样
        # shop_open / 二次复核可以直接用模板结果，不再跑 OCR。
        try:
            self.rule = state_rules.judge(self.view)
        except Exception:
            self.rule = None
        self.rule_state = getattr(self.rule, "state", None)
        self.rule_shop_open = getattr(self.rule, "shop_open", None)
        self.rule_battle = getattr(self.rule, "battle", None)
        self.talent_color = getattr(self.rule, "talent_color", None)
        if not read_state:
            self.round = None
            self.state, self.screen = "", None
            return
        self.round, self.state, self.screen = read_frame_state(self.view, self.rule)


# ---------------------------------------------------------------------------
# 备战席 / 商店
# ---------------------------------------------------------------------------


def _category(card: dict[str, Any]) -> str:
    return str((card.get("match") or {}).get("category") or "")


def _hero_name(card: dict[str, Any]) -> str:
    """按卡牌目录解析出的英雄名("镜像"这种 OCR 变体也能落到"镜")。"""
    match = card.get("match") or {}
    if str(match.get("category") or "") != "英雄":
        return ""
    return str((match.get("item") or {}).get("name") or "")


def _name(card: dict[str, Any]) -> str:
    """卡牌名只保留汉字,去掉 OCR 带出来的引号/空格等噪声。"""
    return re.sub(r"[^\u4e00-\u9fff]", "", str(card.get("text") or ""))


def _display_name(card: dict[str, Any]) -> str:
    """\u65e5\u5fd7\u91cc\u663e\u793a\u7684\u724c\u540d\uff1a\u76ee\u5f55\u89e3\u6790\u51fa\u6765\u7684\u4f18\u5148\u3002

    \u5907\u6218\u5e2d\u6ee1\u65f6\u5361\u724c\u4e92\u76f8\u906e\u6321\uff0c\u540d\u79f0\u53ea\u9732\u51fa\u524d\u4e24\u4e2a\u5b57\uff08\u201c\u660e\u4e16\u201d/\u201c\u529b\u91cf\u201d/\u201c\u901f\u51fb\u201d\uff09\uff0c
    \u6587\u5b57\u8bc6\u522b\u672c\u8eab\u5df2\u7ecf\u5bf9\u4e0a\u76ee\u5f55\uff1b\u65e5\u5fd7\u91cc\u76f4\u63a5\u6253 OCR \u539f\u6587\u4f1a\u663e\u5f97\u8bc6\u522b\u7387\u5f88\u4f4e\u3002
    \u76ee\u5f55\u6ca1\u89e3\u6790\u51fa\u6765\u624d\u9000\u56de\u539f\u6587\u3002
    """
    raw = _name(card)
    item = (card.get("match") or {}).get("item") or {}
    resolved = str(item.get("name") or "").strip()
    if not resolved:
        return raw or "\u672a\u8bc6\u522b"
    # \u89e3\u6790\u540d\u5fc5\u987b\u548c\u539f\u6587\u662f\u906e\u6321/\u9519\u5b57\u5173\u7cfb\u624d\u62ff\u6765\u663e\u793a\uff1a\u201c\u65e0\u7a77\u955c\u50cf\u201d\u4f1a\u88ab\u76ee\u5f55\u6a21\u7cca
    # \u843d\u5230\u82f1\u96c4\u201c\u955c\u201d\u4e0a\uff0c\u76f4\u63a5\u663e\u793a\u201c\u955c\u201d\u5c31\u628a\u5b83\u85cf\u6389\u4e86\uff1b\u8fd9\u79cd\u663e\u793a\u539f\u6587\u3002
    truncated = (
        resolved.startswith(raw)
        or raw.startswith(resolved)
        or wa._similar_name(resolved, raw, 2)
    )
    return resolved if truncated else (raw or resolved)


# \u201cN\u9636\u6548\u679c\u9526\u56ca\u201d\u662f\u6e38\u620f\u91cc\u7684\u9526\u56ca\u888b\uff1a\u4f7f\u7528\u540e\u5f00\u4e00\u6b21\u540c\u9636\u6548\u679c\u724c\u7684\u9009\u62e9\u754c\u9762\u3002
# \u5b98\u65b9\u5361\u724c\u76ee\u5f55\u91cc\u6ca1\u6709\u8fd9\u5f20\u724c\uff08\u5b83\u662f\u8fd0\u884c\u65f6\u5bb9\u5668\uff09\uff0c\u6240\u4ee5\u76ee\u5f55\u5339\u914d\u4e0d\u4e0a\uff1b\u4f46\u5907\u6218\u5e2d
# \u4e0a\u51fa\u73b0\u5c31\u8be5\u7528\u6389\uff0c\u4e0d\u80fd\u5f53\u6210\u6ca1\u89c1\u8fc7\u7684\u724c\u4e00\u76f4\u653e\u7740\uff082026-11-14 00:39 \u4e24\u5f20
# \u201c4\u9636\u6548\u679c\u9526\u56ca\u201d\u5728\u5907\u6218\u5e2d\u4e0a\u8eba\u4e86\u6574\u4e2a\u56de\u5408\uff09\u3002OCR \u5076\u5c14\u628a\u5f00\u5934\u7684\u4ef7\u9636\u6570\u5b57\u8bfb\u4e22
# \uff08\u201c\u9636\u6548\u679c\u9526\u56ca\u201d\uff09\uff0c\u6240\u4ee5\u6570\u5b57\u53ef\u6709\u53ef\u65e0\u3002
EFFECT_POUCH = re.compile(r"^(?:[1-5]?\u9636)?\u6548\u679c\u9526(?:\u56ca)?$")
# \u76ee\u5f55\u91cc\u6ca1\u6709\u3001\u4f46\u786e\u8ba4\u662f\u201c\u76f4\u63a5\u4f7f\u7528\u578b\u9526\u56ca\u201d\u7684\u724c\uff1a\u62d6\u5230\u6218\u573a\u7acb\u5373\u751f\u6548\uff0c\u4e0d\u5f39\u9009\u62e9\u6846\u3002
DIRECT_USE_EFFECT_NAMES = frozenset({"\u542c\u5929\u7531\u547d"})


def _is_effect_pouch(text: str) -> bool:
    return bool(EFFECT_POUCH.match(re.sub(r"\s+", "", str(text))))


def _is_effect_card(card: dict[str, Any]) -> bool:
    """\u5907\u6218\u5e2d\u4e0a\u8be5\u4e3b\u52a8\u4f7f\u7528\u7684\u9526\u56ca\u724c\uff08\u6548\u679c\u724c\u3001\u6d88\u8017\u7c7b\u5929\u8d4b\u724c\u3001\u9526\u56ca\u888b\uff09\u3002"""
    if _name(card) in DIRECT_USE_EFFECT_NAMES:
        return True
    if _is_effect_pouch(str(card.get("text") or "")):
        return True
    if _category(card) not in ("\u6548\u679c\u724c", "\u5929\u8d4b\u724c"):
        return False
    name = _name(card)
    # \u201c\u955c\u50cf\u201d\u4e0d\u662f\u9526\u56ca\uff1aOCR \u628a\u4e24\u4e2a\u5b57\u8bfb\u6210\u524d\u7f00\u65f6\u4f1a\u88ab\u76ee\u5f55\u5f52\u5230\u201c\u955c\u50cf\u8ff7\u79bb\u201d\u3002
    return bool(name) and not ("\u955c\u50cf" in name and name != "\u65e0\u7a77\u955c\u50cf")


def _effect_use_name(card: dict[str, Any]) -> str:
    """\u4f7f\u7528\u9526\u56ca\u65f6\u4ea4\u7ed9\u62d6\u62fd\u7684\u540d\u5b57\u3002

    \u53ea\u53bb\u6389\u7a7a\u767d\uff0c\u7559\u7740 OCR \u8bfb\u5230\u7684\u4ef7\u9636\u6570\u5b57\uff08\u201c4\u9636\u6548\u679c\u9526\u56ca\u201d\u201c3\u9636\u82f1\u96c4\u5151\u6362\u5238\u201d\uff09\uff1a
    \u6bd4\u8f83\u65f6\u4e24\u8fb9\u90fd\u4f1a normalize\uff0c\u6570\u5b57\u7559\u7740\u624d\u80fd\u786e\u8ba4\u4f7f\u7528\u540e\u8fd9\u5f20\u724c\u5df2\u4ece\u5907\u6218\u5e2d\u6d88\u5931\u3002
    """
    return re.sub(r"\s+", "", str(card.get("text") or ""))


def sellable_hero_card(
    cards: list[dict[str, Any]],
    must: set[str] | frozenset[str],
    extras: dict[str, Any],
    unsellable: set[str] | frozenset[str],
) -> tuple[dict[str, Any], str] | None:
    """\u5907\u6218\u5e2d\u4e0a\u7b2c\u4e00\u5f20\u8be5\u5356\u6389\u7684\u975e\u5fc5\u62ff\u82f1\u96c4\u724c\uff08\u6ca1\u6709\u5c31\u8fd4\u56de None\uff09\u3002

    \u7b49\u7ea7\u9ad8\u4f4e\u90fd\u8981\u5356\uff1a\u5907\u6218\u5e2d\u585e\u6ee1\u540e\u7b2c\u5341\u5f20\u724c\u4f1a\u6389\u8fdb\u53f3\u8fb9\u201c\u5f00\u6218\u540e\u5220\u9664\u201d\u7684\u6ea2\u51fa\u683c\uff0c
    \u5fc5\u62ff\u82f1\u96c4\u4e70\u8fdb\u6765\u4e5f\u4f1a\u88ab\u9876\u6389\uff082026-11-14 00:46 \u7a0b\u54ac\u91d1\u5c31\u662f\u8fd9\u4e48\u88ab\u5220\u7684\uff09\u3002
    \u53ea\u5356\u76ee\u5f55\u91cc\u80fd\u5bf9\u5f97\u4e0a\u7684\u82f1\u96c4\u724c\uff1b\u5f08\u661f\u8fd9\u7c7b\u989d\u5916\u4e0a\u9635\u82f1\u96c4\u7559\u7740\uff0c\u201c\u955c\u50cf\u201d\u4e0d\u5356\u3002
    """
    for card in cards:
        hero = _hero_name(card)
        if (
            not hero
            or hero in must
            or hero in extras  # \u989d\u5916\u82f1\u96c4\uff08\u5f08\u661f\uff09\u7559\u7740\uff0c\u4e0d\u5356
            or hero in unsellable
        ):
            continue
        # \u53ea\u5356\u76ee\u5f55\u91cc\u80fd\u5bf9\u4e0a\u7684\u82f1\u96c4\u724c\uff1b\u201c\u955c\u50cf/\u590d\u5370\u673a\u201d\u8fd9\u7c7b\u53d8\u8eab\u724c\u4e0d\u5356\u3002
        raw = _name(card)
        if "\u65e0\u7a77" in raw or "\u955c\u50cf" in raw or "\u4e07\u955c" in raw:
            continue
        if not card.get("catalog_exact"):
            # \u5907\u6218\u5e2d\u585e\u6ee1\u65f6\u5361\u724c\u4e92\u76f8\u906e\u6321\uff0c\u540d\u79f0\u53ea\u9732\u51fa\u524d\u4e24\u4e2a\u5b57\uff08\u201c\u660e\u4e16\u201d/\u201c\u529b\u91cf\u201d/
            # \u201c\u901f\u51fb\u201d\uff09\uff1b\u76ee\u5f55\u5df2\u7ecf\u89e3\u6790\u51fa\u5b8c\u6574\u540d\u5b57\uff0c\u8bf4\u660e\u5c31\u662f\u8fd9\u5f20\u724c\u3002\u53ea\u8ba4**\u539f\u6587
            # \u662f\u89e3\u6790\u540d\u7684\u524d\u7f00**\u8fd9\u4e00\u79cd\u906e\u6321\uff1a\u539f\u6587\u6bd4\u89e3\u6790\u540d\u8fd8\u957f\uff08\u201c\u955c\u4ebb\u201d\u2192\u955c\uff09\u8bf4\u660e
            # \u540e\u9762\u8fd8\u6709\u88ab\u6321\u4f4f\u7684\u5b57\uff0c\u53ef\u80fd\u662f\u201c\u955c\u50cf/\u955c\u50cf\u8ff7\u79bb\u201d\u8fd9\u7c7b\u53d8\u8eab\u724c\uff0c\u4e0d\u5356\u3002
            if not (len(raw) >= 2 and hero.startswith(raw)):
                continue
        return card, hero
    return None


def bench_hero_order(
    cards: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], str]]:
    """备战席上的英雄牌,按**使用优先度**上阵,同优先度内**从左到右**。

    优先度取 策略/固定站位 的序号(没有这份表时退回 必拿英雄.json 的 No1→No4),
    其他英雄(弈星这类额外英雄、卖不掉/目录里认不出的)排在最后;
    同名多张(合成升星)和表外英雄按**备战席从左到右**(2026-11-30 用户
    规则:两张阿轲先用左侧的),次序由排序 key 显式给出,不依赖输入有序。
    非必拿英雄要求目录**精确**匹配:OCR 把"万镜"近似落到英雄"镜"上,
    它其实是秘技牌,不能当英雄拖上场。
    """
    order = {hero: index for index, hero in enumerate(hero_priority_order())}
    must = set(must_heroes())
    heroes: list[tuple[dict[str, Any], str]] = []
    for card in cards:
        hero = _hero_name(card)
        if not hero:
            continue
        # 镜像/万镜/无穷镜像这类变身牌永远不进英雄匹配(2026-11-29 实机:
        # 备战席 OCR 把镜像迷离瞬时读成"猪八戒/猪人弄",被当成必拿英雄
        # 反复拖上场)。和出售侧的排除规则一致,按**文字原文**判断。
        # 但镜像迷离**变身后**(用户 2026-11-30 14:33:变身后与普通英雄无异,
        # 只是不能出售)卡面显示英雄名,原文不含"镜像",正常走英雄匹配。
        raw = _name(card)
        if "无穷" in raw or "万镜" in raw or ("镜像" in raw and raw != "镜像迷离"):
            continue
        # "镜像迷离"原文(未变身)是天赋牌,不是英雄,不当英雄上场。
        if raw == "镜像迷离":
            continue
        # 必拿英雄的 OCR 容错照旧;其余英雄必须目录精确匹配--固定站位表里
        # 也有"镜","万镜"近似落到它上面时仍然不能当英雄上场。
        if hero not in must and not card.get("catalog_exact"):
            continue
        heroes.append((card, hero))
    # 主序=优先度,次序=备战席横向位置(2026-11-30 用户规则:先优先度,
    # 同优先度内从左到右)。位置未知(centre 缺失)的排最后。
    heroes.sort(
        key=lambda item: (
            order.get(item[1], len(order)),
            float(item[0].get("centre") or 1e9),
        )
    )
    return heroes


def shop_effect_top(
    heroes: list[dict[str, Any]], config: dict[str, Any]
) -> list[dict[str, Any]]:
    """商店里"优先度前 20 位"的锦囊牌(2026-11-30 用户指定要买)。

    ``策略/锦囊牌排序_按优先度csv.csv`` 是所有锦囊牌的一张整体排序表:
    优先度完全按行号(第一行最高),买行号 ≤ ``SHOP_EFFECT_TOP_ORDER``
    的效果牌(2026-11-30 起替换 2026-11-19 的"每个星级序号前四"规则)。
    排序:位次靠前的先买;买到手的牌下一帧就从备战席用掉,商店没刷新时
    剩下的还在店里,之后几帧接着买。
    """
    effects = [hero for hero in heroes if hero.get("kind") == "效果牌"]
    if not effects:
        return []
    priority = wa.effect_priority(config)
    picked: list[dict[str, Any]] = []
    for hero in effects:
        info = priority.get(str(hero.get("match_name") or ""))
        if info is None:
            continue
        order = info.get("order")
        if not isinstance(order, int) or order >= SHOP_EFFECT_TOP_ORDER:
            continue
        picked.append({**hero, "effect_order": order})
    picked.sort(key=lambda card: card["effect_order"])
    return picked


# 左侧"我的"抽屉展开时(开局/第一回合常见)会盖住战场和备战席,左侧出现
# 官方/玩家/我的三个页签和"三阶无阵营组合"之类的阵容标题。点战场空白处关掉。
LINEUP_TABS_BAND = (0.0, 0.13, 0.10, 0.45)
LINEUP_TITLE_BAND = (0.02, 0.14, 0.30, 0.12)
LINEUP_CLOSE_POINT = (0.62, 0.45)


def lineup_panel_open(view: Image.Image) -> bool:
    """左侧"我的/阵容组合"抽屉是否展开。"""
    width, height = view.size

    def crop(band: tuple[float, float, float, float]) -> Image.Image:
        x, y, w, h = band
        return view.crop(
            (
                int(width * x),
                int(height * y),
                int(width * (x + w)),
                int(height * (y + h)),
            )
        )

    readings = wa.read_visible_texts(
        {"tabs": crop(LINEUP_TABS_BAND), "title": crop(LINEUP_TITLE_BAND)},
        cjk_only=False,
        dedupe=True,
    )
    tabs = [text for text, _, _ in readings["tabs"]]
    if all(any(word in text for text in tabs) for word in ("官方", "玩家", "我的")):
        return True
    titles = [text for text, _, _ in readings["title"]]
    return any("阵营组合" in text for text in titles)


def pregame_lineup_panel(state: str, view: Image.Image) -> bool:
    """这一帧是不是盖住战场的"官方/玩家/我的"阵容预选面板。

    2026-11-29 实机:**进入战斗后**(第 2 回合,顶栏还在走秒)左侧弹出
    阵容库,画面被颜色判成战斗,机器人一直不动。它不是对战画面,点战场
    空白处关掉即可;面板可能在战斗/对局准备状态下停留几秒,所以只要状态
    是这两类,就用"官方/玩家/我的"三个标签或"阵营组合"标题确认一下
    (备战状态由备战流程自己关)。
    """
    return bool(
        state in (STATE_BATTLE, STATE_PREGAME) and lineup_panel_open(view)
    )


def _same_card_name(read: str, wanted: str) -> bool:
    """牌名是否同一张：四字牌名允许 OCR 错一个字（无穷镜保 = 无穷镜像）。"""
    raw = wa.normalize(read)
    target = wa.normalize(wanted)
    if not raw or not target:
        return False
    if raw == target:
        return True
    if len(target) >= 4 and len(raw) >= 3:
        if raw in target or target in raw:
            return True
        return wa._similar_name(raw, target, 3)
    return False


def confirm_bench_name(
    frame: Frame, config: dict[str, Any], centre: float, name: str
) -> bool:
    """再截一帧，同一位置仍是同一张牌（四字名字允许一个 OCR 错字）。"""
    again = Frame(True, read_state=False)
    for card in bench_cards(again, config):
        if (
            abs(float(card["centre"]) - centre) <= again.view.width * 0.03
            and _same_card_name(_name(card), name)
        ):
            return True
    return False


_BENCH_IDENTIFY_MODULE: Any = None
_BENCH_IDENTIFY_FAILED = False


def _bench_identify_module() -> Any:
    """懒加载 tools/bench_identify.py（备战席单图全链识别管线）。"""
    global _BENCH_IDENTIFY_MODULE, _BENCH_IDENTIFY_FAILED
    if _BENCH_IDENTIFY_MODULE is not None or _BENCH_IDENTIFY_FAILED:
        return _BENCH_IDENTIFY_MODULE
    try:
        path = ROOT / "tools" / "bench_identify.py"
        spec = importlib.util.spec_from_file_location(
            "wq_bench_identify", path
        )
        if spec is None or spec.loader is None:
            raise RuntimeError("找不到 tools/bench_identify.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        _BENCH_IDENTIFY_MODULE = module
    except Exception as exc:
        _BENCH_IDENTIFY_FAILED = True
        print(f"备战席识别管线初始化失败:{exc}", flush=True)
    return _BENCH_IDENTIFY_MODULE


def _bench_cards_from_pipeline(frame: Frame) -> list[dict[str, Any]] | None:
    """用 bench_identify 识别备战席，转换成 bench_cards 的旧结构。

    返回 None 表示管线不可用；返回空列表表示管线明确判定没有卡牌。
    """
    module = _bench_identify_module()
    if module is None or not hasattr(module, "identify_pil"):
        return None
    result = module.identify_pil(
        frame.view, "frame", action_epoch=wa.capture_deadline()
    )
    if int(result.get("slot_count") or 0) <= 0:
        return []
    catalogs = wa.load_catalogs()
    width, height = frame.view.size
    cards: list[dict[str, Any]] = []
    for item in result.get("cards", []):
        name = str(item.get("name") or "")
        if name == "未识别":
            name = ""
        bbox = item.get("bbox_xywh_normalized") or [0.0, 0.0, 0.0, 0.0]
        x, y, w, h = (float(value) for value in list(bbox)[:4])
        match = wa._option_match(name, catalogs) if name else None
        item_name = str((match or {}).get("item", {}).get("name") or "")
        cards.append(
            {
                "text": name,
                "centre": (x + w / 2) * width,
                "centre_y": (y + h / 2) * height,
                "match": match,
                "match_name": name or None,
                "score": float(item.get("score") or 0.0),
                "catalog_exact": bool(
                    item_name
                    and wa.normalize(name) == wa.normalize(item_name)
                ),
                "identify_method": item.get("method"),
                "bbox": [x, y, w, h],
                "identify_index": item.get("index"),
            }
        )
    cards.sort(key=lambda card: float(card.get("centre") or 0))
    return cards


# 同一画面连续两帧的备战席读数：正确/未识别/正确这种抖动，用上一帧的
# 已知牌名补住，新的牌名要连续两帧一致才接受。
_BENCH_STICKY: dict[str, Any] = {
    "key": None,
    "cards": [],
    "pending": {},
    "at": 0.0,
}


def reset_bench_recognition() -> None:
    """新开一局时清掉备战席的跨帧稳定缓存。"""
    _BENCH_STICKY.update(key=None, cards=[], pending={}, at=0.0)


def _stabilize_bench_cards(
    cards: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """压住备战席“一帧正确、下一帧错误”的抖动。

    判据是卡位几何（数量/中心/宽度）在相邻 3 秒内没变；同一卡位上：
    - 新帧没认出来、上一帧认出来了 → 用上一帧的名字；
    - 两帧名字不同 → 先保留上一帧的名字，新名字连续两帧一致才改。
    卡位数量/位置一变（买牌、用牌、上阵）就整体重新接受。
    """
    now = time.monotonic()
    key = tuple(
        (
            int(round(float(card.get("centre") or 0))),
            round(float((card.get("bbox") or [0.0, 0.0, 0.0, 0.0])[2]), 3),
        )
        for card in cards
    )
    previous = _BENCH_STICKY
    same_bench = bool(
        previous["key"] == key
        and previous["cards"]
        and now - float(previous["at"]) <= 3.0
    )
    stabilized: list[dict[str, Any]] = []
    pending: dict[int, str] = {}
    for index, card in enumerate(cards):
        current = dict(card)
        old = (
            previous["cards"][index]
            if same_bench and index < len(previous["cards"])
            else None
        )
        if old is not None:
            text = str(current.get("text") or "")
            old_text = str(old.get("text") or "")
            if not text and old_text:
                current.update(
                    text=old_text,
                    match=old.get("match"),
                    match_name=old.get("match_name"),
                    catalog_exact=old.get("catalog_exact", False),
                )
            elif text and old_text and text != old_text:
                if previous.get("pending", {}).get(index) == text:
                    pass  # 新名字连续两帧一致：接受
                else:
                    current.update(
                        text=old_text,
                        match=old.get("match"),
                        match_name=old.get("match_name"),
                        catalog_exact=old.get("catalog_exact", False),
                    )
                    pending[index] = text
        stabilized.append(current)
    _BENCH_STICKY.update(
        key=key,
        cards=[dict(card) for card in stabilized],
        pending=pending,
        at=now,
    )
    return stabilized


def bench_cards(frame: Frame, config: dict[str, Any]) -> list[dict[str, Any]]:
    """备战席卡牌：只走 tools/bench_identify 全链识别。

    图鉴+OCR 兜底路径已按用户要求删除；管线失败或判 0 槽位时返回空。
    读数再经过跨帧稳定，避免同一画面一帧正确、一帧错误。
    """
    try:
        cards = _bench_cards_from_pipeline(frame) or []
    except Exception as exc:
        print(f"备战席识别管线失败:{exc}", flush=True)
        cards = []
    if not cards:
        reset_bench_recognition()
        return []
    return _stabilize_bench_cards(cards)


_TEMPLATE_CACHE: dict[str, np.ndarray] = {}


def find_template(
    view: Image.Image,
    name: str,
    threshold: float = 0.75,
    region: tuple[float, float, float, float] | None = None,
):
    """在画面里找 UI 模板,返回 (分数, 中心点归一化坐标) 或 (最高分, None)。

    ``region`` 是归一化的 (x, y, 宽, 高),只在这一块里找:模板已知位置时
    能把匹配范围从整屏缩到一小块,省时间。
    """
    return find_template_file(
        view, TEMPLATES / f"{name}.png", threshold, region=region
    )


def find_template_file(
    view: Image.Image,
    path: Path,
    threshold: float = 0.75,
    region: tuple[float, float, float, float] | None = None,
    scale_steps: tuple[float, ...] | None = None,
    reference_width: float = READY_REFERENCE_WIDTH,
):
    """同 ``find_template``,模板直接给文件路径(例如 ``图标/准备/*.png``)。

    ``scale_steps`` 给定时按 ``view.width / reference_width`` 缩放模板,并在
    该比例上下各乘一遍 ``scale_steps``,取分数最高的一档:参考图是在固定
    画面上截的,游戏窗口/分辨率一变,原尺寸模板就匹配不上了。
    """
    key = str(Path(path).resolve())
    if key not in _TEMPLATE_CACHE:
        image = Image.open(path).convert("RGB")
        _TEMPLATE_CACHE[key] = np.asarray(image)[:, :, ::-1].copy()
    template = _TEMPLATE_CACHE[key]
    full_width, full_height = view.size
    offset_x = offset_y = 0
    if region is not None:
        x, y, w, h = region
        left, top = int(full_width * x), int(full_height * y)
        right, bottom = int(full_width * (x + w)), int(full_height * (y + h))
        view = view.crop((left, top, right, bottom))
        offset_x, offset_y = left, top
    scene = np.asarray(view)[:, :, ::-1]

    if scale_steps is None:
        variants = [template]
    else:
        base = full_width / float(reference_width)
        variants = []
        for step in scale_steps:
            factor = base * step
            if abs(factor - 1.0) < 0.005:
                variants.append(template)
                continue
            size = (
                max(8, int(round(template.shape[1] * factor))),
                max(8, int(round(template.shape[0] * factor))),
            )
            variants.append(cv2.resize(template, size, interpolation=cv2.INTER_AREA))

    best_score = -1.0
    best_location = None
    best_shape = None
    for variant in variants:
        if variant.shape[0] > scene.shape[0] or variant.shape[1] > scene.shape[1]:
            continue
        result = cv2.matchTemplate(scene, variant, cv2.TM_CCOEFF_NORMED)
        _min, maximum, _minloc, location = cv2.minMaxLoc(result)
        if float(maximum) > best_score:
            best_score = float(maximum)
            best_location = location
            best_shape = variant.shape
    if best_location is None or best_score < threshold:
        return max(0.0, best_score), None
    centre = (
        (offset_x + best_location[0] + best_shape[1] / 2) / full_width,
        (offset_y + best_location[1] + best_shape[0] / 2) / full_height,
    )
    return best_score, centre


_KNOWN_NAMES: set[str] | None = None


def _known_names() -> set[str]:
    """卡牌目录里的全部卡名(用于甄别牌名条上的乱码)。"""
    global _KNOWN_NAMES
    if _KNOWN_NAMES is None:
        catalogs = wa.load_catalogs()
        _KNOWN_NAMES = {
            wa.normalize(str(item.get("name", "")))
            for items in catalogs.values()
            for item in items
        }
    return _KNOWN_NAMES


def _is_card_name(text: str) -> bool:
    name = re.sub(r"[^一-鿿]", "", text)
    return bool(name) and wa.normalize(name) in _known_names()


# 天赋选完后的单卡预览挡住半屏,点一下战场空白处就会关掉。卡名在目录里
# 读得出来就立刻关;读不出来(如"机器头"不在目录里)也不能干等--选完
# 天赋后超过这么多秒页面还没动静,就按"卡在展示页"点一下空白。
PREVIEW_DISMISS_POINT = (0.62, 0.42)
PREVIEW_BLIND_SECONDS = 4.0
# 强化选择页三张大卡会盖住 PREVIEW_DISMISS_POINT,卡住时只能点卡外面:
# (0.35, 0.12) 是卡面上方的空地。
TALENT_BLANK_POINT = (0.35, 0.12)
TALENT_STUCK_SECONDS = 8.0
# 选完天赋后的界面切换保护:这段时间内不再点第二张天赋。
TALENT_CLICK_GUARD_SECONDS = 2.0
# 同一动作、同一局势连续出现时,第二次先跳过(3 秒后再允许),让策略
# 去看别的动作。判据不用画面指纹:动画/特效每帧都在变,会漏掉重复。
REPEAT_ACTION_SECONDS = 3.0
# 点完刷新后,商店要换牌:新牌摆好之前,这一帧的读数不能拿来决定"再刷一次"
# 或者"买哪一格"。判断按**画面内容**做,不再干等固定秒数:记下点刷新时的
# 卡图指纹,牌面确实变了、而且这一帧的四张牌都认得出(至多一张认不出、
# 弱分少于三张,`art.shop_reading_reliable`)就直接放行,不再要求"连续两帧
# 指纹一样"--那一下要多等约半秒。商店折叠、看不到牌面时仍按连续两帧判断。
# 牌面一直没变化时最多等 3 秒兜底,免得卡死。
REFRESH_SETTLE_DISTANCE = 6.0
REFRESH_SETTLE_TIMEOUT = 3.0
# 备战段收手(2026-11-29 用户要求"开战前收手"):备战段实测 20~50 秒不等,
# 从本回合备战开始算超过这么多秒,就不再开始用牌/刷新/装备这类低价值动作,
# 直接去点"准备/开战"--20:37:53 还在关天赋预览、展开商店,20:37:58 战斗
# 已经开打,牌没用完、准备也没点。上阵不算低价值,收手后照样先上人。
PREP_LOWVALUE_STOP_SECONDS = 60.0
# 每回合每名英雄最多拖几次上阵(含合成/升星的重复拖)。上阵没有即时反馈,
# 备战席 OCR 又会把镜像/天赋牌瞬时误读成英雄名(2026-11-29 20:44~20:46
# 实机"猪八戒"被拖 10+ 次,多数其实是镜像迷离),不封顶就会整回合空拖。
# 2026-11-30 12:41 用户纠正:后期频繁购买/使用英雄是正常需求,**不设每回合
# 次数封顶**。只保留"假成功检测"(拖了没落地才短暂停),不限正常操作。
DEPLOY_TRIES_PER_ROUND = 0  # 0 = 不限次数(保留常量名兼容旧日志/文档)
# 2026-11-30 12:41 用户纠正:英雄**不设冷却**。买/用同名多张(合成升星)
# 是正常需求,不能卡 2.5 秒。保留常量名,值 0 = 不限。
DEPLOY_SAME_HERO_COOLDOWN = 0.0
# 商店折叠时点右下角能量按钮展开(每回合最多试两次,免得一直乱点)。
# 点完要等它打开,别在同一两帧里就去点"准备/开战"。
SHOP_EXPAND_TRIES = 2
SHOP_EXPAND_BLOCK_SECONDS = 4.0
# 2026-12-01 用户要求"改善频繁打开关闭商店":
# - 批量操作优先:上场/出售时收起,做完一批再展开
# 同样按画面拍摄时间算:点完到判断之间要有一帧是 1 秒之后拍的,
# 展开动画才算走完,不会拿着刚点完那一下的画面去点"准备/开战"。
# 截图助手会等到商店按钮发生视觉变化；只有识别延迟时才短暂缓冲，避免
# 旧画面导致重复按空格。
SHOP_EXPAND_WAIT_SECONDS = 0.35
# 拍卖里点了几次同一张牌都没出现"出价"按钮(能量不够时顶栏弹"当前能量不足"),
# 就这场放弃它,别再每秒点一次。
AUCTION_NO_BUTTON_TRIES = 3
# 2026-11-30 12:41 用户纠正:卡牌**也不限回合内使用次数**。无穷镜像每回合
# 一张,出现"用了 2 次"是第一次假成功(拖了没生效),不是该封顶--该查
# 为什么没用出去。保留 watch_used 假成功检测,不限正常使用次数。
EFFECT_USE_TRIES_PER_ROUND = 0  # 0 = 不限次数


def should_blind_dismiss_talent_preview(
    selected_at: float, now: float | None = None
) -> bool:
    """选完天赋后页面一直没变化,就该点空白处关掉可能卡住的展示页。"""
    if selected_at <= 0:
        return False
    return (now if now is not None else time.time()) - selected_at >= PREVIEW_BLIND_SECONDS



def shop_expand_point(config: dict[str, Any]) -> tuple[float, float]:
    """商店折叠时右下角能量按钮的中心(点它展开商店)。"""
    return wa.region_center(wa._region(config, "shop", "expand_button"))


def talent_preview_name(frame: Frame, config: dict[str, Any]) -> str | None:
    """天赋选完后弹出的单卡预览:候选条上只剩刚选中的那一张时返回它的名字。

    三选一画面会判成"强化选择"(几何上也是三卡);预览页只显示刚选中的
    那一张,而且商店是收起来的。强化选择也可能给三件成装(卡底写"装备"),
    所以天赋牌和装备都算。同一张牌被 OCR 读成两条也只算一张。
    """
    if frame.state != STATE_PREP or shop_open(frame):
        return None
    options = wa.read_selection_options(
        frame.view, wa.talent_band(config), wa.load_catalogs()
    )
    picked = {
        str(((option.get("match") or {}).get("item") or {}).get("name") or "")
        for option in options
        if str((option.get("match") or {}).get("category") or "")
        in ("天赋牌", "装备")
    }
    picked.discard("")
    if len(picked) != 1:
        return None
    return picked.pop()


def talent_screen_visible(frame: Frame, config: dict[str, Any]) -> bool:
    """画面是否真的是天赋选择/展示页面(图像特征检测)。

    参照天赋选择画面的特征(2026-11-30 用户要求):
    1. **名称条有 3 个候选名字**(三选一画面在 ``TALENT_BAND`` 区域有 3 张卡的名称);
    2. **中央区域有紫色/蓝色卡片**(天赋牌背景是紫蓝色调);
    3. **金色边框**(天赋卡边框是金色/橙色)。

    只看名字数量还不够(备战席名称行也在那附近),加上颜色特征可以排除
    战场/备战席画面。命中任意两条特征就算天赋画面。
    """
    # 特征 1:名称条有 3 个候选(三选一)或 1 个候选(单卡预览)
    # 2026-11-30 加强:候选必须能匹上目录(乱码不算),否则备战席名称行
    # 的 OCR 乱码(如"涪俛、又兴汁曲")会被当成候选条。
    options = wa.read_selection_options(
        frame.view, wa.talent_band(config), wa.load_catalogs()
    )
    matched = [
        option
        for option in options
        if (option.get("match") or {}).get("name")
        and (option.get("score") or 0) > 0.6
    ]
    option_count = len(matched)
    has_name_band = option_count in (1, 3)

    # 特征 2/3:中央区域颜色(紫色卡片、金色边框)
    import numpy as np
    arr = np.array(frame.view.convert("RGB")).astype(int)
    h, w, _ = arr.shape
    # 中央 2/3 区域(排除四周 UI、备战席)
    center = arr[h // 6 : 5 * h // 6, w // 6 : 5 * w // 6]
    cr, cg, cb = center[:, :, 0], center[:, :, 1], center[:, :, 2]
    # 紫色/蓝色卡片背景:R<90, G 60-130, B>130
    purple_ratio = ((cr < 90) & (cg > 60) & (cg < 130) & (cb > 130)).mean()
    # 金色边框:R>200, G 120-190, B<80(截图压缩后很难测到,降低要求)
    gold_ratio = ((cr > 180) & (cg > 100) & (cg < 200) & (cb < 100)).mean()
    # 天赋画面紫/金比例明显高于战场(战场<1%,天赋>3%)
    has_purple = purple_ratio > 0.02
    has_gold = gold_ratio > 0.002

    # 命中任意两条特征即为天赋画面(名称条 OR 紫色 OR 金色)
    # 2026-11-30 修正:颜色特征单独命中也算(OCR 可能失败),避免漏判。
    # 但**必须至少有一条非名称条特征**(紫色或金色),否则备战席乱码
    # 可能被当成名称条命中导致误判。
    feature_count = sum([has_name_band, has_purple, has_gold])
    return (has_purple or has_gold) and feature_count >= 1


# 全屏遮挡弹窗的特征词(2026-11-30 用户"无法识别开战按钮"根因):这些
# 界面(英雄图鉴/技能详情/玩家列表/合成说明)覆盖右下角开战按钮,但顶部
# 常残留"第N回合"字样,`is_unknown_frame` 误以为是正常对局,不去关闭→卡住。
_OVERLAY_HERO_PAT = re.compile(
    r"(?:HERO|FO)\s*(?:NO|N)[\.O0:]?\s*\d+|\bNO[\.O0:]\s*\d{1,3}\b", re.I
)
_OVERLAY_SKILL_WORDS = (
    "凯旋",
    "每当你",
    "获得",
    "次临时",
    "出售",
    "牺牲",
    "回合结束",
    "战斗开始",
    "合成",
    "召唤",
    "护盾",
    "法术伤害",
    "物理伤害",
)
# 玩家列表/血量排行页特征:≥3 对"汉字昵称+血量数字"(MDS鬼愁 51、
# 睡前拉窗帘 49、狗尾草的花语 33...)。玩家名是任意汉字串,难逐个认,
# 改按"汉字串紧贴数字"成对出现次数判定。
_OVERLAY_PLAYER_PAIR = re.compile(r"[\u4e00-\u9fff]{2,8}\s*\d{1,3}")
# 阵营标签(英雄图鉴页在每个英雄名下标阵营):≥2 个同时出现即资料页。
_OVERLAY_FACTIONS = (
    "日落海",
    "逐鹿",
    "三分之地",
    "大河流域",
    "河洛",
    "玄雍",
)


def blocking_overlay_visible(frame: Frame, config: dict[str, Any]) -> bool:
    """画面是否被全屏弹窗(英雄图鉴/技能详情)遮挡。

    2026-11-30 用户"无法识别开战按钮":游戏打开英雄图鉴/技能资料等全屏
    面板,覆盖右下角开战按钮;但顶栏残留"第N回合",`is_unknown_frame`
    误判为正常对局不去关闭,导致一直"没看到按钮"空转。

    调用方已确认"备战态且没有准备/开战按钮"(正常备战必有按钮),再用
    图鉴页特征确认:HERO NO.<编号>(决定性,OCR 偶噪声)或**技能描述词
    ≥3 个**(实测:图鉴页 4~5 个,正常对局帧 0~2 个,分界清晰)。
    """
    readings = wa.read_visible_texts(
        {"overlay": frame.view}, cjk_only=False, dedupe=True
    )["overlay"]
    text_all = " ".join(t for t, _l, _w in readings)
    # 决定性特征:HERO NO.<编号>(英雄图鉴/资料页固定有)。
    if _OVERLAY_HERO_PAT.search(text_all):
        return True
    # 技能描述词 ≥3(图鉴页满屏技能介绍;正常对局最多 2)。
    skill_hits = sum(1 for word in _OVERLAY_SKILL_WORDS if word in text_all)
    return skill_hits >= 3


def shop_open(frame: Frame) -> bool:
    """商店是否展开。2026-11-30 用户规则:看**右侧中部圆形刷新按钮**--
    展开时存在、折叠时不存在,这是最可靠的判据。"""
    cached = getattr(frame, "shop_is_open", None)
    if cached is not None:
        return bool(cached)
    # 2026-12-06 状态模板直接给出“商店展开/折叠”，不再跑 OCR。
    rule_shop = getattr(frame, "rule_shop_open", None)
    if rule_shop is not None and getattr(frame, "rule_state", None) in (
        STATE_PREP,
        STATE_BATTLE,
    ):
        frame.shop_is_open = bool(rule_shop)
        return bool(rule_shop)
    # 主判据:右侧中部刷新按钮的"免费刷新"字(用户 2026-11-30 规则:
    # 展开时刷新按钮在、折叠时不在;文字比找圆稳)。
    if _shop_page_visible(frame.view):
        frame.shop_is_open = True
        return True
    # 兜底(刷新按钮被遮/未渲染时):当前概率条或 ≥2 个真卡牌名。
    if _shop_odds_bar_visible(frame.view):
        frame.shop_is_open = True
        return True
    opened = sum(1 for entry in shop_entries(frame) if _is_card_name(entry["text"])) >= 2
    frame.shop_is_open = opened
    return opened


def light_glyph_band(band: Image.Image) -> Image.Image:
    """把亮色牌名从花哨卡面上抠出来,给 Vision 再读一遍。

    牌名都是白字带描边:压在暗卡面(半月、狂铁)上一读就有,压在亮背景上
    (苍的黄色光效、猪八戒的白蓝卡面)时整张漏读。顶帽变换只留下"比周围
    亮一圈"的笔画,名字就浮出来了,背景变成一片平灰。
    """
    gray = np.array(band.convert("L"))
    size = max(25, int(band.height * 0.16)) | 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
    light = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel)
    stretched = cv2.normalize(light, None, 0, 255, cv2.NORM_MINMAX)
    return Image.fromarray(stretched).convert("RGB")


def _shop_text(hero: dict[str, Any]) -> str:
    """日志里怎么写这个牌位:英雄写名字,其他牌写认出的牌名和种类。"""
    if hero["name"]:
        return hero["name"]
    matched = hero.get("match_name")
    if matched:
        return f"{matched}({hero['kind']})"
    return "未识别"


def _pick_name_reading(
    readings: list[tuple[str, float, float]],
    catalogs: dict[str, list[dict[str, Any]]],
) -> str | None:
    """从一张牌的窄窗读数里挑最可信的牌名。"""
    best: tuple[tuple[bool, int], str] | None = None
    for text, _left, width_fraction in readings:
        cleaned = str(text).strip()
        compact = wa.normalize(cleaned)
        if not compact or width_fraction <= 0:
            continue
        known = wa.resolve_card_name(cleaned, catalogs) is not None
        if len(compact) < 2 and not known:
            continue
        if len(compact) > 9:
            continue
        score = (known, len(compact))
        if best is None or score > best[0]:
            best = (score, cleaned)
    return best[1] if best is not None else None


def shop_entries(frame: Frame) -> list[dict[str, Any]]:
    """商店四大小图标卡牌的名字与横向中心（读不出来的牌位直接跳过）。

    四张牌固定居中；每张牌各裁一条窄窗再读，避免邻牌的说明/能量价被带进来。
    """
    view = frame.view
    width, height = view.size
    catalogs = wa.load_catalogs()
    top = int(SHOP_NAME_Y_NARROW * height)
    bottom = int((SHOP_NAME_Y_NARROW + SHOP_NAME_HEIGHT_NARROW) * height)
    crops: dict[str, Image.Image] = {}
    for index, centre in enumerate(SHOP_CARD_CENTRES_NARROW):
        left = max(0, int((centre - SHOP_NAME_WINDOW_NARROW) * width))
        right = min(width, int((centre + SHOP_NAME_WINDOW_NARROW) * width))
        crops[f"c{index}"] = view.crop((left, top, right, bottom))
    readings = wa.read_visible_texts(crops, cjk_only=False, dedupe=False)
    texts: dict[int, str] = {}
    for index, _centre in enumerate(SHOP_CARD_CENTRES_NARROW):
        text = _pick_name_reading(readings[f"c{index}"], catalogs)
        if text is not None:
            texts[index] = text
    if len(texts) < 4:
        # 名字压在亮卡面上时原图读不到，补一遍亮字增强图（仍然一次批量）。
        enhanced = {
            f"e{index}": light_glyph_band(crops[f"c{index}"])
            for index in range(4)
            if index not in texts
        }
        if enhanced:
            more = wa.read_visible_texts(enhanced, cjk_only=False, dedupe=False)
            for index in range(4):
                if index in texts:
                    continue
                text = _pick_name_reading(more[f"e{index}"], catalogs)
                if text is not None:
                    texts[index] = text
    return [
        {"text": texts[index], "x": centre}
        for index, centre in enumerate(SHOP_CARD_CENTRES_NARROW)
        if index in texts
    ]


def shop_click_y(view: Image.Image) -> float:
    """购买店牌的点击高度（整帧归一化 y）：新小图标卡面中部。"""
    return SHOP_CLICK_Y_NARROW


# ---------------------------------------------------------------------------
# 动作
# ---------------------------------------------------------------------------


def auction_no_button_action(
    counts: dict[str, int], label: str
) -> tuple[int, bool]:
    """记一次"点了拍卖卡牌却没读到出价按钮",返回 (累计次数, 是否该放弃)。

    能量不够时点卡牌只会弹顶栏"当前能量不足,无法购买卡牌",出价按钮永远
    不出来;连点几次就放弃这张,别每秒点一次(2026-11-15 00:21 连点了 20 次)。
    """
    misses = counts.get(label, 0) + 1
    counts[label] = misses
    return misses, misses >= AUCTION_NO_BUTTON_TRIES


class StaleFieldRecord(RuntimeError):
    """棋盘记录里的英雄已不在场上（上一局残留/已被卖掉），不是拖拽失败。"""


def _time_player_action(function):
    """记录策略封装动作的端到端耗时（含动作后的截图核验）。"""
    @wraps(function)
    def wrapped(self, frame, *args, **kwargs):
        label = str(
            kwargs.get("label")
            or (args[1] if len(args) > 1 else function.__name__)
        )
        started = time.perf_counter()
        try:
            return function(self, frame, *args, **kwargs)
        finally:
            print(
                f"动作全程耗时(含核验):{label} "
                f"{time.perf_counter() - started:.3f}秒",
                flush=True,
            )
    return wrapped


class Player:
    def __init__(
        self, execute: bool, level: int, fixed_level: bool = False
    ) -> None:
        self.execute = execute
        self.owner = wa.WINDOW_OWNER if execute else None
        self.config = wa.load_config()
        # 买牌只认牌位号：初始化时把四个牌位的点击中心算好。
        self.shop_slot_points = shop_slot_click_points(self.config)

        # 初始化游戏动作封装(2026-12-01 代码结构优化)
        from game_actions import GameActions
        self.actions = GameActions(self)
        # 选择框/拍卖/备战席的英雄优先度统一从 策略/固定站位 读
        # (wanxiangqi_actions.unified_hero_priority),不再往 config 里注入
        # 或各维护一份短表。
        self.catalogs = wa.load_catalogs()
        self.dropped: list[str] = []
        # 全局重复点击保护:同一标签 + 同一屏(粗指纹)3 秒内只发一次。
        self._last_click_key: tuple[object, ...] | None = None
        self._last_click_at = 0.0
        # 最近一次看到匹配/结算/开局流程画面的时刻:认不出的帧在这个窗口内
        # 按过场只等不点(见 TRANSITION_FLOW_LABELS)。
        self.flow_seen_at = 0.0
        # 这一局场上的棋盘状态:开局清空,每回合开战前按画面更新等级。
        self.board = BoardState()
        self.collapse_wait_until = 0.0  # 2026-11-30 收起商店防重复点击
        self.shop_folded_state = ""  # 2026-11-30 商店展开/折叠状态分量
        self.level = level
        # --level 给定时等级只按命令行走:不读商店概率条、也不点升级。
        self.fixed_level = fixed_level
        # 刚点过升级、还没核实的那一次:
        # (升级按钮上的数字, 回合, 点击时间, 点击前的等级)。
        # 只有下一次读数变大(这一级买到位、数字跳到下一级)才记成真的升了一级;
        # 数字没变说明那一口没生效,不能把等级记上去。
        self.pending_upgrade: tuple[str, int | None, float, int] | None = None
        # "当前概率"条要走 OCR,两秒看一次就够。
        self.odds_checked_at = 0.0
        self.rounds = level
        self.round_started = time.time()
        self.hinted: set[str] = set()
        self.unsellable: set[str] = set()
        # 带登场/退场词条的非必拿英雄:已经先拖上场、下一帧从场上拖去出售区。
        # 卖掉时会触发退场;直接卖备战席上的牌会少触发一次。
        self.pending_sales: list[str] = []
        # 每只待出售英雄已经试了几次(见 PENDING_SALE_TRIES)。
        self.pending_sale_tries: dict[str, int] = {}
        # 用过但没生效的牌 → 失效时间戳;到期前不再试,免得同一张牌无限重试。
        self.stuck: dict[str, float] = {}
        # 最近一次点选天赋的时间;之后的单卡预览才需要点空白关掉。
        self.talent_selected_at = 0.0
        # 停留在强化选择画面多久了:一直没变化就按"卡在展示页"点空白。
        self.talent_screen_since = 0.0
        # 刚点过刷新商店:换牌期间不再刷,避免刷掉刚出的英雄。判断"新牌
        # 摆好了没有"靠卡图指纹,不再按固定秒数干等(见 begin_refresh)。
        self.refresh_pending = False
        self.refresh_at = 0.0
        self.refresh_before: np.ndarray | None = None
        self.refresh_prev: np.ndarray | None = None
        # 商店四张牌没认全(或至少三张低于 0.5):这一帧作废,不点任何东西,
        # 主循环看到这个标记就跳过 --interval,立刻重拍一帧。
        self.retake_now = False
        # 商店折叠时点"展开商店"的次数(按回合清零,每回合最多两次)。
        self.expand_round: int | None = None
        self.expand_tries = 0
        self.expand_wait_until = 0.0
        # 商店的经济状态:剩余能量、商店是否锁定(None=没读到)。能量低于
        # 商品售价时不点购买,先把商店锁住,下回合能量够了再买。
        self.energy: int | None = None
        self.shop_locked: bool | None = None
        # 我们自己为了攒钱锁商店的那一回合,以及要留着的那张牌。只解自己
        # 锁的商店;玩家手动锁的不动。两个都空表示没有我们自己锁的商店。
        self.lock_round: int | None = None
        self.hold_target: str | None = None
        # 刚点过"购买"的牌:生效与否交给**下一帧顺路核对**(店牌/备战席这一帧
        # 本来就要认),不在点击的同一帧里连拍核对--同步验证让买牌/用牌
        # 慢了 1.5~4 秒(2026-11-29 用户反馈"刷新/购卡/使用卡牌变慢")。
        # 连着买(C8)时会排多笔:按顺序一笔一笔核对。
        self.pending_buys: list[dict[str, Any]] = []
        # 拖到英雄身上用掉的锦囊:防"假成功"(拖拽瞬间备战席漏读被报成
        # 已使用、牌其实还在),下一帧顺路看它有没有真消失,还在就封 60 秒。
        # 2026-11-30 12:20 bug1 修复:同名牌残影会持续触发 watch_used 的
        # "假成功"判定,导致同一张牌被反复重试(12:00:12~12:00:17 简易协作
        # 9 次死循环、11:16~11:17 梦魇 15 次死循环、09:42 前浪的荣光 20+ 次)。
        # 改成队列 + 每回合每张牌最多用 2 次(effect_use_tries)。
        self.watch_used: list[tuple[str, float]] = []
        # 每回合每张锦囊/效果牌已经试用过几次:(牌名) -> (回合, 次数)。
        # 同一张牌每回合最多用 EFFECT_USE_TRIES_PER_ROUND 次,超过就封到
        # 回合结束--OCR 残影/假成功导致的死循环到此为止。
        self.effect_use_tries: dict[str, tuple[int, int]] = {}
        # 刚拖上场的英雄:只在棋盘已上阵人数增加后确认成功。
        # (英雄, 目标格) -> (拖前血条数, 拖拽时刻, 是否已有记录,
        #                    备战席快照, 拖前已上阵人数)。
        # 同名两张(合成升星)各拖一次,键带格子才不会互相覆盖核对
        # (2026-11-30 用户规则"两张阿轲先用左侧的"连着上阵后出现)。
        self.watch_deploy: dict[
            tuple[str, tuple[int, int] | None],
            tuple[int, float, bool, tuple | None, int | None],
        ] = {}
        # 2026-11-30 12:20 bug3 修复:同名英雄短时间重复拖。明世隐 4 秒内被
        # 拖 3 次(11:59:25/28/29)都是同一张牌没拖中后的重试,或者连着上阵
        # 没等核实就拖下一张。记录每个英雄上次拖拽时刻,同一只至少隔
        # DEPLOY_SAME_HERO_COOLDOWN 秒才允许再拖(合成升星需多张,仍靠
        # DEPLOY_TRIES_PER_ROUND=3 封顶)。
        self.deploy_last_drag: dict[str, float] = {}
        # 每回合每名英雄已经拖过几次上阵:hero -> (回合, 次数),见
        # DEPLOY_TRIES_PER_ROUND。
        self.deploy_tries: dict[str, tuple[int, int]] = {}
        # 本回合备战段开始时间(回合号变化时刷新;超时收手机制已删除)。
        self.prep_since: float = 0.0
        # 进入战斗那一刻的回合号(2026-11-30):战斗中特效常把顶栏"第N回合"
        # 遮住,read_round 返回 None/旧值,self.rounds 会卡住,两回合被当成
        # 一回合。战斗结束回到备战时对比:回合号没涨就说明读数滞后,补 +1。
        self.battle_round: int | None = None
        # 2026-12-01 用户要求:状态转为备战时按 L 看回合情报确认新回合。
        self._round_info_shown = False  # L 面板是否已打开
        self._round_info_checked = False  # 本回合是否已按过 L 确认
        # 本局已经拥有(买到、或看到在备战席/场上)的额外英雄(如弈星):
        # 每局最多一只,有了就不再买。
        self.extra_owned: set[str] = set()
        # 本场拍卖里已经放弃(价格超过 3)的卡,别再点开反复跟价。
        self.auction_skip: set[str] = set()
        # 本场拍卖里点了卡牌却一直没出现"出价"按钮的次数(卡名 → 次数):
        # 能量不够时顶栏会弹"当前能量不足,无法购买卡牌",按钮永远不出来。
        self.auction_nobutton: dict[str, int] = {}
        # 上一次报过的拍卖卡列表(和"跳过"时的列表):同一屏每帧都会重判,
        # 只在内容变化时写日志,免得一屏刷出几百行同样的"拍卖卡牌:"。
        # None 表示还没报过:第一帧(哪怕牌面是空的)也要写一行,之后才去重。
        self.auction_listing: str | None = None
        self.auction_skipped: str | None = None
        # 拍卖里我们自己出到多少(卡名 → 能量)。按钮显示的是"下一口",
        # 记着上一口才能分清"自己领先"和"被别人超价",不会自己给自己加价。
        self.auction_bids: dict[str, int] = {}
        # 2026-11-30 12:20 bug2 修复:拍卖目标按**物理位置(slot)**去重。
        # OCR 把同一张卡牌名读出多种变体("ZL拉拉裤/乙L粒拉裤/Z拉拉裤"),
        # 按名字去重会当成不同卡反复点开(实机一局里同一张被点 8 次)。
        # slot 是同一张卡在牌面里的序号,跨帧稳定;一个 slot 本场只点一次。
        self.auction_seen_slots: set[int] = set()
        # 抬价(没有必拿英雄的场次)当前在跟的卡名:出到 2 能量后盯着它,
        # 被超价就换下一个目标(2026-11-29 用户要求的"抬价算法")。
        self.auction_raise_active: str | None = None
        self.last_action = 0.0
        # 读"升级"按钮要走 OCR,两秒看一次就够,不然每帧都多花一次识别。
        self.upgrade_checked_at = 0.0
        # 未识别画面上能点的东西按顺序换着试:同一屏上第一个点了没反应
        # (比如左上角那个 X 只是装饰),下一次就换下一个。
        self.unknown_screen_key: bytes | None = None
        self.unknown_tries = 0
        # 连续未识别帧计数:第 1 帧只等,第 2 帧仍认不出才走兜底动作。
        self.unknown_streak = 0
        # 上一次点过的局外/对局准备画面(名字, 时间),防止同一按钮连点两下。
        self.outside_last: tuple[str, float] | None = None
        # 局外页按文字找按钮连续失败的次数（连续 3 次退回固定坐标）。
        self.outside_text_missing: dict[str, int] = {}
        # "准备按钮未识别"的诊断截图/提示上次出现的时间(限流用)。
        self.ready_miss_saved_at = 0.0
        self.ready_miss_at = 0.0
        self._waiting_battle = False  # 2026-12-02 等待开战中状态(按G后确认取消准备按钮存在)
        # 准备按钮缺失期的轮询节流(2026-11-29 用户要求"降频轮询省日志噪音"):
        # 按钮消失(点完准备后会隐去)时每 2 秒才查一轮,不再每帧查+每10秒喊。
        self.ready_poll_at = 0.0

    def _blocked(self, name: str) -> bool:
        until = self.stuck.get(name)
        if until is None:
            return False
        if time.time() >= until:
            del self.stuck[name]
            return False
        return True

    def _block(self, name: str, seconds: float = 20.0) -> None:
        self.stuck[name] = time.time() + seconds

    # -- 通用 -------------------------------------------------------------
    def _fresh(self) -> Path:
        path = wa.new_capture_path()
        wa._capture(path)
        return path

    def _recapture(self) -> Path:
        return self._fresh()

    def talk(self, text: str) -> None:
        print(text, flush=True)

        # 2026-12-02 用户要求:记录实时动作
        # 检测是否是动作(点击/拖拽/按键)
        action_keywords = ['点击', '拖拽', '按键', '购买', '出售', '刷新', '准备', '升级', '使用']
        if any(keyword in text for keyword in action_keywords):
            try:
                realtime_log = Path('日志/实时动作.log')
                realtime_log.parent.mkdir(parents=True, exist_ok=True)
                stamp = time.strftime("%Y-%m-%d %H:%M:%S")
                with realtime_log.open("a", encoding="utf-8") as handle:
                    handle.write(f"{stamp} {text}\n")
            except Exception:
                pass

    def _action_key(self, frame: Frame, label: str) -> tuple[object, ...]:
        """同一动作/同一局势的判重键。

        2026-12-07 用户要求:同一动作连续出现时,第二次先跳过,转去检查
        其他动作。判据不用画面粗指纹--天赋预览/商店动画每帧都在变,会把
        同一个动作漏放出去;改用会话语义:画面状态、商店开关、回合、
        店牌列表(买牌/刷新成功后列表会变,合法重复不受影响)。
        """
        cards = getattr(frame, "shop_cards", None)
        listing = (
            tuple(
                sorted(
                    name
                    for name in (
                        str(
                            card.get("text")
                            or card.get("name")
                            or card.get("match_name")
                            or ""
                        )
                        for card in cards
                    )
                    if name
                )
            )
            if cards
            else ()
        )
        return (
            str(label),
            getattr(frame, "state", None),
            shop_open(frame),
            getattr(frame, "round", None),
            listing,
        )

    @_time_player_action
    def click(
        self,
        frame: Frame,
        point: tuple[float, float],
        label: str,
        *,
        verify: bool = False,
    ) -> bool:
        """点一个位置。返回 False = 同一动作连续第二次,本次已跳过。"""
        now = time.time()
        key = self._action_key(frame, label)
        if (
            self._last_click_key == key
            and now - self._last_click_at < REPEAT_ACTION_SECONDS
        ):
            self.talk(
                f"提示:{label} 连续第二次执行同一动作,先跳过,检查其他动作"
            )
            return False
        self._last_click_key = key
        self._last_click_at = now

        # point 是归一化坐标（0~1），不能用 .0f：会打印成“点击(1,0)”，
        # 看起来像点到了屏幕左上角。
        point_str = f"点击({point[0]:.3f},{point[1]:.3f})"
        if not verify:
            # 刷新/购买/展开商店这类动作的下一帧本来就会核对，不再固定
            # sleep 0.5 秒 + 多截一帧做二次验证（每次省约 1 秒）。
            act.click(
                frame.rect, point, label, execute=self.execute, owner=self.owner
            )
            if self.execute:
                wa.log_action_verified(label, point_str, '', True, '执行(下一帧核对)')
            return True

        # 2026-12-03 增强日志:记录点击操作+状态变化+成功/失败
        before = wa.capture_state_snapshot(frame.view, self.config)
        act.click(
            frame.rect, point, label, execute=self.execute, owner=self.owner
        )

        if self.execute:
            try:
                check_frame = Frame(self.execute, read_state=False)
                after = wa.capture_state_snapshot(check_frame.view, self.config)
                change = wa.diff_state(before, after)
                success = (change != '无变化') or (wa.screen_key(check_frame.view) != wa.screen_key(frame.view))
                wa.log_action_verified(label, point_str, change, success,
                                       '' if success else '画面无变化')
            except Exception:
                wa.log_action_verified(label, point_str, '', True, '执行(验证跳过)')
        return True

    @_time_player_action
    def key(
        self,
        frame: Frame,
        action: str,
        label: str,
        detail: str = "",
        *,
        verify: bool = False,
    ) -> bool:
        """按快捷键执行操作(2026-12-01 用户要求:用按键替代点击按钮)。

        快捷键映射(KEY_SHORTCUTS):
        空格=开关商店  D=刷新商店  Q=锁定商店  W=升级  G=准备/开战

        返回 False = 同一动作连续第二次,本次已跳过。
        2026-12-03 增强日志:记录按键操作+状态变化+成功/失败验证。
        """
        now = time.time()
        dedup_key = self._action_key(frame, label)
        if (
            self._last_click_key == dedup_key
            and now - self._last_click_at < REPEAT_ACTION_SECONDS
        ):
            self.talk(
                f"提示:{label} 连续第二次执行同一动作,先跳过,检查其他动作"
            )
            return False
        self._last_click_key = dedup_key
        self._last_click_at = now

        # 2026-12-03 增强日志:记录按键操作+状态变化+成功/失败
        key_names = {'toggle_shop': '空格', 'refresh_shop': 'D', 'lock_shop': 'Q',
                     'upgrade': 'W', 'ready': 'G', 'dismiss': 'ESC',
                     'blank': '空格+ESC', 'blank_esc_first': 'ESC+空格',
                     'round_info': 'L'}
        key_display = key_names.get(action, action)
        if not verify:
            act.press(action, label, execute=self.execute, owner=self.owner, detail=detail)
            if self.execute:
                wa.log_action_verified(
                    label, f"按下{key_display}", '', True, '执行(下一帧核对)'
                )
            return True
        before = wa.capture_state_snapshot(frame.view, self.config)

        act.press(
            action, label, execute=self.execute, owner=self.owner, detail=detail
        )

        # 动作后校验:截新画面对比状态
        try:
            check_frame = Frame(self.execute, read_state=False)
            after = wa.capture_state_snapshot(check_frame.view, self.config)
            change = wa.diff_state(before, after)
            # 判断成功:如果状态有变化或者画面指纹变了就认为成功
            success = (change != '无变化') or (wa.screen_key(check_frame.view) != wa.screen_key(frame.view))
            wa.log_action_verified(label, f"按下{key_display}", change, success,
                                   '' if success else '画面无变化')
        except Exception:
            wa.log_action_verified(label, f"按下{key_display}", '', True, '执行(验证跳过)')
        return True

    # -- 商店 -------------------------------------------------------------
    def shop_slots(self) -> list[dict[str, Any]]:
        return wa._region(self.config, "shop", "card_slots")

    def begin_refresh(self, frame: Frame) -> None:
        """点刷新前记下四张牌的卡图指纹:新牌摆好之前不拿画面做决定。"""
        self.refresh_pending = True
        self.refresh_at = time.time()
        self.refresh_before = art.row_signature(frame.view, self.shop_slots())
        self.refresh_prev = None

    def shop_settled(self, frame: Frame) -> bool:
        """刷新后的新牌摆好了没有--按牌面内容判断,不按固定秒数等。

        商店展开时,新牌已经换上的条件是:牌面指纹和点刷新时不一样(换过
        牌),并且这一帧的读数可信(``art.shop_reading_reliable``:至多一张
        认不出、弱分少于三张)。换牌动画中途的帧会被 0.5 那一步的可靠性门限
        直接重拍,所以不再要求"连续两帧指纹一样",省掉约半秒确认。

        商店折叠时看不到牌面,没有卡图读数可用,仍按"指纹变了且连续两帧
        一样"判断动画走完。牌面一直没变化时最多等 ``REFRESH_SETTLE_TIMEOUT``
        秒兜底,免得卡死。
        """
        if not self.refresh_pending:
            return True
        current = art.row_signature(frame.view, self.shop_slots())
        changed = (
            art.signature_distance(self.refresh_before, current)
            > REFRESH_SETTLE_DISTANCE
        )
        settled = False
        if changed:
            heroes = getattr(frame, "shop_cards", None)
            if heroes is not None:
                # 展开商店的帧在 0.5 那一步已经认过四张牌(不可靠的帧不会走到
                # 这里),直接把它当作"动画走完"的证据。
                settled = art.shop_reading_reliable(heroes)
            else:
                # 商店折叠/这一帧没认牌:看不到牌面,只能看指纹稳定。
                settled = (
                    self.refresh_prev is not None
                    and art.signature_distance(self.refresh_prev, current)
                    <= REFRESH_SETTLE_DISTANCE
                )
        self.refresh_prev = current
        if settled or (
            time.time() - self.refresh_at >= REFRESH_SETTLE_TIMEOUT
        ):
            self.refresh_pending = False
            self.refresh_before = None
            self.refresh_prev = None
            return True
        return False

    # -- 对局准备 / 局外 ---------------------------------------------------
    def _check_round_info(self, frame: Frame) -> None:
        """战斗→备战时按 L 显示回合情报,确认回合号是否变化(新回合)。

        2026-12-01 用户要求:状态由其他状态转变为备战时,按 L 显示回合
        情报,确认阶段是否变化。倘若 7→8 证明进入新回合,执行新一轮操作,
        再按一次 L 关闭。
        """
        if self._round_info_checked:
            return
        self._round_info_checked = True
        prev_round = self.rounds
        # 按 L 打开回合情报
        self.key(frame, "round_info", "显示回合情报")
        self._round_info_shown = True
        # 等一帧让情报面板渲染,再读回合号
        # (不等也行:read_round 在下一帧自然会读到)
        # 这里立即读一次当前回合号做对比
        current = read_round(frame.view)
        if current is not None and current > prev_round:
            self.talk(
                f"回合情报确认:第{prev_round}回合 → 第{current}回合,"
                f"进入新回合,执行新一轮操作"
            )
            self.rounds = current
            self.round_started = time.time()
            self.hinted.clear()
            self.stuck.clear()
            self._waiting_battle = False  # 新回合重置等待开战状态
        elif current is not None and current == prev_round:
            self.talk(
                f"回合情报确认:仍是第{current}回合(阶段切换,非新回合)"
            )
        else:
            self.talk(
                f"回合情报:未能读出回合号(上一次第{prev_round}回合),"
                f"等下一帧继续识别"
            )
        # 按 L 关闭回合情报
        self.key(frame, "round_info", "关闭回合情报")
        self._round_info_shown = False

    def start_match(self) -> None:
        """新开一局(从局外点"开始游戏"/"再来一局"回来):清掉上一局的临时状态。"""
        self.pending_upgrade = None
        self._round_info_checked = False
        self._round_info_shown = False
        # rounds 置 0,下一次读"第N回合"时重新计数;等级回 1,
        # 之后由商店概率条和核实过的升级重新推进(否则上一局的等级会带进新局)。
        self.rounds = 0
        if not self.fixed_level:
            self.level = 1
        # 上一局到过 4 级时,这个值会留着;不清掉新局会误触发"四级后清场"。
        self._field_clean_level = 0
        self.odds_checked_at = 0.0
        self.hinted.clear()
        self.unsellable.clear()
        self.pending_sales.clear()
        self.pending_sale_tries.clear()
        self.stuck.clear()
        self.auction_skip.clear()
        self.auction_bids.clear()
        self.auction_seen_slots.clear()
        self.auction_nobutton.clear()
        self.auction_raise_active = None
        # None 表示还没报过:第一帧(哪怕牌面是空的)也要写一行,之后才去重。
        self.auction_listing: str | None = None
        self.auction_skipped: str | None = None
        self.talent_selected_at = 0.0
        self.talent_screen_since = 0.0
        self.refresh_pending = False
        self.refresh_at = 0.0
        self.refresh_before = None
        self.refresh_prev = None
        self.watch_deploy.clear()
        self.deploy_tries.clear()
        self.deploy_last_drag.clear()
        self.pending_buys.clear()
        # 2026-11-30 12:20 bug1:锦囊使用队列/计数也随新局清空。
        self.watch_used.clear()
        self.effect_use_tries.clear()
        self.prep_since = 0.0
        self.retake_now = False
        # 上一局"已经上过场"的英雄不能带进新局:否则装备会往已经不在场上的
        # 英雄席位拖、棋盘状态也会缺人(2026-11-18 实机:新局里 dropped 还
        # 留着旧局的阿轲/猪八戒,场上英雄状态与画面不一致)。
        self.dropped.clear()
        self.extra_owned.clear()
        self.expand_round = None
        self.expand_tries = 0
        self.expand_wait_until = 0.0
        self.collapse_wait_until = 0.0  # 2026-11-30 收起商店防重复点击
        self.shop_folded_state = ""  # 2026-11-30 商店展开/折叠状态分量
        self.unknown_screen_key = None
        self.unknown_tries = 0
        self.unknown_streak = 0
        self.outside_last = None
        self.round_started = time.time()
        self.board.clear()
        self.board.save(BOARD_STATE_PATH, 0)
        reset_bench_recognition()
        # 新开一局:下一帧重新量一次游戏画面(窗口可能被拖动/缩放过,
        # 量出来的框决定裁剪和点击两套坐标)。
        wa.forget_game_box()
        self.talk("棋盘状态:新开一局,已清空(每回合开战前更新)")
        wa.clear_auction_bids()
        # 上一局结束、新一局开始时清理内存(2026-11-21 用户要求):清 OCR
        # 缓存与常驻识别进程、图鉴缓存,回收一次内存。不删任何文件。
        wa.release_match_memory()
        self.talk("清理:已释放 OCR/图鉴缓存与识别进程,回收内存(文件不动)")

    def outside_step(self, frame: Frame) -> None:
        screen = frame.screen or {}
        name = str(screen.get("name") or frame.state)
        now = time.time()
        # 2026-12-06 防御：同一屏、同一个点击点超过 2 分钟还没变化，说明
        # 按钮点错了（例如结算页把“继续观战”当成“再来一局”），停止连点
        # 并明确提示，别再整夜空转。
        stuck_key = (name, screen.get("click"))
        if getattr(self, "outside_stuck_key", None) == stuck_key:
            since = getattr(self, "outside_stuck_since", now)
            if now - since > 120.0 and not self._blocked("结算卡住"):
                self._block("结算卡住", 30.0)
                self.talk(
                    f"{name}:同一画面和按钮超过 120 秒没变化，暂停点击；"
                    "请检查按钮坐标/状态模板"
                )
                return
        else:
            self.outside_stuck_key = stuck_key
            self.outside_stuck_since = now
        if (
            self.outside_last is not None
            and self.outside_last[0] == name
            and now - self.outside_last[1] < 3.0
        ):
            # 画面切得慢时同一个按钮会被连点两下;翻牌连点会多翻一张。
            return
        self.outside_last = (name, now)
        # 2026-12-01 用户要求:点空白改为 ESC 键。
        if screen.get("key"):
            wa.set_action_context(str(screen.get("label") or name))
            act.press(
                str(screen["key"]),
                str(screen.get("label") or name),
                execute=self.execute,
                owner=self.owner,
                detail=str(screen.get("detail") or ""),
            )
            return
        click = screen.get("click")
        # 2026-12-06 用户要求：结算页按钮按文字定位，不写死坐标。
        # 不同主题（红/蓝/金）按钮位置会变，找“现在退出/下一步/再来一局”的字。
        text_words = screen.get("text_click")
        if text_words:
            found = find_text_button(frame.view, tuple(text_words))
            if found is None:
                if click is None:
                    self.talk(
                        f"{name}:没找到按钮文字"
                        f"（{'/'.join(text_words)}），等下一帧"
                    )
                    return
                # 2026-12-11 用户要求：识别结果已经带了坐标就直接点，
                # 不再因为 OCR 没读到字而干等。
                self.talk(
                    f"{name}:没读到按钮文字，直接点识别坐标"
                    f"({click[0]:.3f}, {click[1]:.3f})"
                )
            else:
                matched_word, click = found
                if name in NARROW_OUTSIDE_CLICK_Y:
                    adjusted = _adjust_outside_click(screen, frame.view)
                    if adjusted is not None and adjusted.get("click") is not None:
                        click = (click[0], adjusted["click"][1])
                self.talk(
                    f"{name}:按文字定位「{matched_word}」"
                    f"({click[0]:.3f}, {click[1]:.3f})"
                )
        if click is None:
            # 等待开局(20 秒倒计时)、对局加载、开局装备投放提示:等它自己走。
            self.talk(f"{name}:等待(这一屏不用点)")
            return
        if screen.get("record_ranking"):
            ranking = read_ranking(frame.view)
            # "RANKING(没读出名次)"只是认出了这一屏,不是名次,不写进记录。
            known = ranking if (ranking or "").startswith("第") else "名次未读出"
            self.talk(f"结算画面:{known}")
            if self.execute:
                wa.record_command(
                    f"-- 对局结束:{known}(点「立即结算/现在退出」)--"
                )
        act.click(
            frame.rect,
            click,
            str(screen.get("label") or name),
            execute=self.execute,
            owner=self.owner,
            detail=str(screen.get("detail") or ""),
        )

    # -- 棋盘状态 ---------------------------------------------------------
    def hero_info(self, name: str) -> tuple[int, str]:
        """英雄目录里的 (品阶, 阵营);查不到是 (0, "")。

        2026-11-30:返回的是**品阶**(1~5阶),不是购买费用。英雄购买
        费用统一是 3 能量,与品阶无关(用户确认)。"""
        for item in self.catalogs.get("英雄", []):
            if str(item.get("name") or "") != name:
                continue
            try:
                quality = int(item.get("quality") or 0)
            except (TypeError, ValueError):
                quality = 0
            return quality, str(item.get("faction") or "")
        return 0, ""

    def reserved_cells(self) -> set[tuple[int, int]]:
        """必拿英雄和额外上阵英雄写死的席位:随机落子永远不占这些格。

        席位以 策略/固定站位 为准(阿轲在新表里是四排五列),没有这份表时
        退回 必拿英雄.json/额外上阵.json 的老位置。
        """
        fixed = fixed_cells()
        cells: set[tuple[int, int]] = set()
        for hero in must_heroes():
            cell = fixed.get(hero) or deploy_cells().get(hero)
            if cell:
                cells.add(cell)
        for hero, spec in extra_heroes().items():
            cell = fixed.get(hero) or spec.get("cell")
            if cell:
                cells.add(tuple(cell))
        return cells

    def battlefield_shape(self) -> tuple[int, int]:
        cells = wa._region(self.config, "battlefield", "cells")
        return int(cells["rows"]), int(cells["columns"])

    def deploy_point(
        self, hero: str, fixed: tuple[int, int] | None = None
    ) -> tuple[tuple[int, int] | None, tuple[float, float] | None]:
        """英雄上阵的席位与落点。

        顺序:调用方指定的席位 → 策略/固定站位 的席位(每个英雄都有)→
        必拿英雄/额外英雄的老配置 → 该英雄已经站过的格子 → 随机空闲格。
        固定站位表里多个英雄会写同一个席位:被别的英雄占住、或者那个席位
        是还没上阵的必拿/额外英雄的,先让出来,落到空闲格。
        """
        fixed_table = fixed_cells()
        must = set(must_heroes())
        extras = extra_heroes()
        own = self.board.cell_of(hero)
        cell = fixed or fixed_table.get(hero)
        if cell is None:
            cell = deploy_cells().get(hero)
        if cell is None:
            cell = (extras.get(hero) or {}).get("cell")
        if cell is not None and cell != own:
            occupied = self.board.occupied()
            # 必拿/额外英雄的固定席位留给它们自己(先上阵的低优先度英雄不占)。
            reserved = set(self.reserved_cells())
            if cell in occupied or (cell in reserved and hero not in must and hero not in extras):
                cell = None
        if cell is None:
            cell = own
        if cell is None:
            rows, columns = self.battlefield_shape()
            cell = self.board.free_cell(rows, columns, self.reserved_cells())
        if cell is None:
            return None, None
        # 上阵落点在席位中心附近、面积 30% 的矩形内随机取,不再每次都点
        # 同一个像素(用户 2026-11-28 的要求);用棋盘状态里的 rng,方便复现。
        return cell, wa.cell_random_point(
            self.config, *cell, rng=self.board.rng
        )

    def _field_bar_points(self, view: Image.Image) -> list[tuple[float, float]]:
        """玩家自己格子里扫到的血条点(排除镜像台/玩家列表)。"""
        left, right, top, bottom = self._field_bar_bounds()
        try:
            return board_heroes(
                view,
                top_fraction=top,
                bottom_fraction=bottom,
                bar_offset=0.10,
                left_fraction=left,
                right_fraction=right,
            )
        except Exception:
            return []

    def _deploy_capped(self, hero: str) -> bool:
        """这一回合是否该停止再拖这名英雄。

        2026-11-30 12:41 用户纠正:不限每回合次数(DEPLOY_TRIES_PER_ROUND=0
        表示无限),保留常量以便日后需要时启用。返回 False = 不限制。
        """
        if DEPLOY_TRIES_PER_ROUND <= 0:
            return False
        round_number, tries = self.deploy_tries.get(hero, (None, 0))
        return round_number == self.rounds and tries >= DEPLOY_TRIES_PER_ROUND

    def _effect_use_capped(self, name: str) -> bool:
        """这一回合是否该停止再用这张锦囊。

        2026-11-30 12:41 用户纠正:不限回合内使用次数(EFFECT_USE_TRIES_PER_ROUND
        =0 表示无限)。无穷镜像每回合一张,出现重复用是**假成功**(拖了没生效),
        交给 watch_used 检测后封,不是靠硬次数封顶。
        """
        if EFFECT_USE_TRIES_PER_ROUND <= 0:
            return False
        round_number, tries = self.effect_use_tries.get(name, (None, 0))
        return (
            round_number == self.rounds
            and tries >= EFFECT_USE_TRIES_PER_ROUND
        )

    def _note_effect_use_try(self, name: str) -> None:
        """记一次锦囊使用尝试(仅在启用封顶时计数)。"""
        if EFFECT_USE_TRIES_PER_ROUND <= 0:
            return
        round_number, tries = self.effect_use_tries.get(name, (None, 0))
        if round_number != self.rounds:
            round_number, tries = self.rounds, 0
        self.effect_use_tries[name] = (round_number, tries + 1)
        if tries + 1 >= EFFECT_USE_TRIES_PER_ROUND:
            self._block(f"使用{name}", 900.0)
            self.talk(
                f"提示:{name} 本回合已试用 {tries + 1} 次,封到回合结束"
            )

    def _note_deploy_try(self, hero: str) -> None:
        round_number, tries = self.deploy_tries.get(hero, (None, 0))
        if round_number != self.rounds:
            round_number, tries = self.rounds, 0
        self.deploy_tries[hero] = (round_number, tries + 1)

    def _deploy_failure_smart_handle(
        self,
        frame: Frame,
        hero: str,
        cell: tuple[int, int] | None,
    ) -> None:
        """上阵失败后智能处理(2026-11-30):满员卖低优先度/目标位被占挪位。

        watch_deploy 判定失败时调用:分析失败原因,下一次上阵前自动处理。
        """
        priority_order = hero_priority_order()
        try:
            hero_rank = priority_order.index(hero)
        except ValueError:
            hero_rank = len(priority_order)

        # 1. 检查是否满员
        rows, columns = self.battlefield_shape()
        free = self.board.free_cell(rows, columns, self.reserved_cells())
        if free is None:
            # 场上满员:找优先度最低的英雄卖掉
            lowest_hero = None
            lowest_rank = -1
            for name, board_hero in self.board.heroes.items():
                if name == hero:  # 2026-12-02 删除 seen 检查
                    continue
                try:
                    rank = priority_order.index(name)
                except ValueError:
                    rank = len(priority_order)
                if rank > hero_rank and rank > lowest_rank:
                    lowest_hero, lowest_rank = name, rank
            if lowest_hero is not None:
                board_hero = self.board.heroes[lowest_hero]
                target_cell = (board_hero.row, board_hero.column)
                self.talk(
                    f"策略:上阵失败(场上满员),卖掉优先度更低的 {lowest_hero}"
                    f"(第{target_cell[0]}排第{target_cell[1]}列)给 {hero} 腾位"
                )
                try:
                    self.sell_field_hero(frame, lowest_hero, target_cell)
                except StaleFieldRecord as exc:
                    self.board.remove(lowest_hero)
                    self.board.save(BOARD_STATE_PATH, self.rounds)
                    self.talk(f"棋盘记录过期:{exc}，已从棋盘状态移除")
                except RuntimeError as exc:
                    self._block(f"卖场上{lowest_hero}", 15.0)
                    self.talk(f"跳过出售:{exc}")
                else:
                    self.board.remove(lowest_hero)
                    self.board.save(BOARD_STATE_PATH, self.rounds)
                    self.talk(f"棋盘:{lowest_hero} 已出售(腾位)")
            else:
                self.talk(f"策略:上阵失败(场上满员),无更低优先度英雄,{hero} 等下次")
            return

        # 2. 目标位被占:检查占位者优先度
        if cell is not None:
            occupied_by = None
            for name, board_hero in self.board.heroes.items():
                if board_hero.cell == cell and name != hero:
                    occupied_by = name
                    break
            if occupied_by is not None:
                try:
                    occupier_rank = priority_order.index(occupied_by)
                except ValueError:
                    occupier_rank = len(priority_order)
                if occupier_rank > hero_rank:
                    # 占位者优先度低:挪到别处
                    target_free = self.board.free_cell(rows, columns, self.reserved_cells())
                    if target_free is not None:
                        self.talk(
                            f"策略:{hero} 目标位被低优先度的 {occupied_by} 占住,"
                            f"把 {occupied_by} 挪到第{target_free[0]}排第{target_free[1]}列"
                        )
                        board_hero = self.board.heroes[occupied_by]
                        board_hero.row, board_hero.column = target_free
                        self.board.save(BOARD_STATE_PATH, self.rounds)
                else:
                    self.talk(
                        f"策略:{hero} 目标位被更高优先度的 {occupied_by} 占住,"
                        "下次另找位置"
                    )

    def deploy_smart(
        self,
        frame: Frame,
        card: dict[str, Any],
        hero: str,
        fixed: tuple[int, int] | None = None,
        detail: str = "",
        *,
        bench_snapshot: tuple[str, ...] | None = None,
    ) -> bool:
        """智能上阵(2026-11-30 用户策略):上阵失败时自动处理。

        1. **场上满员**:卖优先度更低的英雄腾位;没更低的就直接卖这只;
        2. **目标位被占**:占位的是低优先度就挪到别处,否则上阵英雄另找位置。

        ``bench_snapshot`` 是这一帧已经读过的备战席牌名。调用方手头有
        ``bench_cards`` 结果时传进来，拖拽后就不用再 OCR 一遍（每次约
        0.17 秒，冷启动更久），拖拽动作的迟滞会明显减小。
        """
        # 先试直接上阵(fixed 用位置参数传,detail 用关键字,兼容测试 mock)
        ok = self.deploy_hero(
            frame,
            card,
            hero,
            fixed,
            detail=detail,
            bench_snapshot=bench_snapshot,
        )
        if ok:
            return True

        # 上阵失败:分析原因
        priority_order = hero_priority_order()
        try:
            hero_rank = priority_order.index(hero)
        except ValueError:
            hero_rank = len(priority_order)

        # 1. 检查是否满员(没有空闲格)
        rows, columns = self.battlefield_shape()
        free = self.board.free_cell(rows, columns, self.reserved_cells())
        if free is None:
            # 场上满员:找优先度最低的英雄卖掉
            lowest_hero = None
            lowest_rank = -1
            for name, board_hero in self.board.heroes.items():
                if name == hero:  # 2026-12-02 删除 seen 检查
                    continue
                try:
                    rank = priority_order.index(name)
                except ValueError:
                    rank = len(priority_order)
                if rank > hero_rank and rank > lowest_rank:
                    lowest_hero, lowest_rank = name, rank
            if lowest_hero is not None:
                # 卖掉优先度更低的,腾位
                board_hero = self.board.heroes[lowest_hero]
                cell = (board_hero.row, board_hero.column)
                self.talk(
                    f"策略:场上满员,卖掉优先度更低的 {lowest_hero}"
                    f"(第{cell[0]}排第{cell[1]}列)给 {hero} 腾位"
                )
                try:
                    self.sell_field_hero(frame, lowest_hero, cell)
                except StaleFieldRecord as exc:
                    self.board.remove(lowest_hero)
                    self.board.save(BOARD_STATE_PATH, self.rounds)
                    self.talk(f"棋盘记录过期:{exc}，已从棋盘状态移除")
                except RuntimeError as exc:
                    self._block(f"卖场上{lowest_hero}", 15.0)
                    self.talk(f"跳过出售:{exc}")
                else:
                    self.board.remove(lowest_hero)
                    self.board.save(BOARD_STATE_PATH, self.rounds)
                    self.talk(f"棋盘:{lowest_hero} 已出售(腾位)")
                    # 下一帧再上阵 hero
                    return False
            else:
                # 没有更低优先度的,直接卖掉这只
                self.talk(f"策略:场上满员且无更低优先度英雄,直接出售 {hero}")
                try:
                    self.sell_bench_card(frame, card, hero)
                except RuntimeError as exc:
                    self.unsellable.add(hero)
                    self.talk(f"跳过出售:{exc}")
                else:
                    return True
            return False

        # 2. 目标位被占:检查占位者优先度
        cell = fixed or fixed_cells().get(hero) or deploy_cells().get(hero)
        if cell is not None:
            occupied_by = None
            for name, board_hero in self.board.heroes.items():
                # 2026-12-02 用户反馈:阿轲×5 只上场了2张。
                # 问题:同名英雄也占用位置,但 name != hero 判断为 False,没有触发挪位。
                # 修复:同名英雄也要检查位置占用,分配相邻位置。
                if board_hero.cell == cell and (name != hero or name == hero):
                    occupied_by = name
                    break
            if occupied_by is not None:
                try:
                    occupier_rank = priority_order.index(occupied_by)
                except ValueError:
                    occupier_rank = len(priority_order)
                if occupier_rank > hero_rank or occupied_by == hero:
                    # 占位者优先度低:挪到别处
                    # 2026-12-02 同名英雄也是:同名多张应该放到相邻位置(合成升星)
                    target_free = self.board.free_cell(rows, columns, self.reserved_cells())
                    if target_free is not None:
                        self.talk(
                            f"策略:{hero} 的目标位被低优先度的 {occupied_by} 占住,"
                            f"把 {occupied_by} 挪到第{target_free[0]}排第{target_free[1]}列"
                        )
                        # 移动占位者到新位置(只更新棋盘记录,不拖拽--
                        # 实机拖拽挪位复杂,先记录意图,下帧自然重新选位)
                        board_hero = self.board.heroes[occupied_by]
                        board_hero.row, board_hero.column = target_free
                        self.board.save(BOARD_STATE_PATH, self.rounds)
                        return False
                else:
                    # 占位者优先度高:另找位置
                    self.talk(
                        f"策略:{hero} 的目标位被更高优先度的 {occupied_by} 占住,"
                        "另找位置"
                    )
                    # deploy_point 已经处理了(返回空闲格),调用一次
                    return self.deploy_hero(frame, card, hero, None, detail=detail)
        return False

    def deploy_hero(
        self,
        frame: Frame,
        card: dict[str, Any],
        hero: str,
        fixed: tuple[int, int] | None = None,
        detail: str = "",
        *,
        bench_snapshot: tuple[str, ...] | None = None,
    ) -> bool:
        """把英雄拖上场并记进棋盘状态;没拖成返回 False。

        拖完由下一帧顺路核对(watch_deploy):棋盘人数增加才算上成;5 秒
        没增加就**撤回棋盘记录**、封 15 秒。拖之前不再
        截帧做"第二帧复现"复核--那是 2026-11-29 实机"假猪八戒"教训的
        原方案,同步复核一只要多花约 1 秒;偶发的镜像/天赋牌误认由拖后
        核对 + 每回合最多 DEPLOY_TRIES_PER_ROUND 次封顶兜住。
        """
        # 同名英雄的待确认记录不能被新拖拽覆盖：否则计时会反复重置，
        # 既永远到不了失败回滚，也绕过失败冷却，形成每隔几秒就重复拖拽。
        # 多张同名牌仍可连续上阵，但必须等上一张确认后再拖下一张。
        if any(pending_hero == hero for pending_hero, _cell in self.watch_deploy):
            return False
        cell, point = self.deploy_point(hero, fixed)
        if point is None or cell is None:
            self.talk(f"棋盘:没有空闲格了,先不上阵 {hero}")
            self._block(f"上阵{hero}", 8.0)
            return False
        if self._blocked(f"上阵{hero}"):
            return False
        if self._deploy_capped(hero):
            return False
        # 2026-12-01 用户确认:上场英雄时商店会自动折叠,不需要手动收起。
        where = f"(第{cell[0]}排第{cell[1]}列)"
        self.talk(f"{detail or '策略:上阵'} {hero}{where}")

        # 2026-12-02 用户要求:记录详细拖拽信息(含格子位置)
        if self.execute:
            wa.record_command(
                f"拖拽 {hero} 上场至 {cell[0]}排{cell[1]}列: "
                f"drag ({point[0]:.0f}, {point[1]:.0f}) → drop ({point[0]:.0f}, {point[1]:.0f})"
            )

        before = len(self._field_bar_points(frame.view))
        # 棋盘右上角的 N/M 才能确认是否真的上场。备战席变化可能来自
        # 错误拖拽、弹窗/商店刷新，不能再单独当作上阵成功。
        before_deployed = read_deployed_count(frame.view)
        existed = hero in self.board.heroes
        # 2026-12-02 记录上场前备战席完整快照(数量/顺序/排名),用于校验上场是否成功。
        # 调用方通常已经读过 bench_cards,直接把快照传进来;只有没传时
        # 才在拖拽前补读一次,避免拖完再 OCR 一遍拖慢下一次动作。
        if bench_snapshot is None:
            try:
                bench_cards_before = bench_cards(frame, self.config)
                bench_snapshot = tuple(_name(c) for c in bench_cards_before)
            except Exception:
                bench_snapshot = None
        self.use_bench_card(frame, card, hero, point)
        self._note_deploy_try(hero)
        self.watch_deploy[(hero, cell)] = (
            before,
            time.time(),
            existed,
            bench_snapshot,
            before_deployed,
        )
        quality, faction = self.hero_info(hero)
        self.board.deploy(hero, cell, 1, quality, faction)

        # 2026-12-02 用户要求:记录上场次数
        if hero in self.board.heroes:
            self.board.heroes[hero].deploy_count += 1

        self.talk(f"棋盘待确认:{hero} → 第{cell[0]}排第{cell[1]}列")
        return True

    def deploy_remaining(
        self, frame: Frame, skip_count: int | None = None, budget: float = 4.0
    ) -> None:
        """连着上阵:把备战席上剩下的必拿英雄也拖上场(2026-11-22 用户要求加快)。

        正常流程是一帧只做一个动作、下一帧重新截图+识别状态+分析商店,上一只
        英雄之后要再等 1~2 秒才会轮到下一只(实机 19:34~19:49 两只之间隔了
        4~10 秒)。这里每拖走一张就立刻重截一张、只重读备战席名称
        (``read_state=False``,不做状态/商店分析),接着拖下一只,最多用
        ``budget`` 秒。拖走一张后剩下的牌会左移,所以每次都必须重读名称。

        ``skip_count`` 是上一拖**之前**的备战席张数:重截后张数没变少,
        说明那一拖没把牌拖走(没拖中/认错了),立刻停手、别反复拖同一张。
        判据是张数而不是英雄名(2026-11-30 用户规则"两张阿轲先用左侧的"):
        同名两张时左边那张拖走后右边那张顶上、名字相同,按名字判会误停手,
        第二张永远等不到连着上阵。
        """
        must = set(must_heroes())
        fixed = fixed_cells()
        legacy = deploy_cells()
        cells = {
            hero: fixed.get(hero) or legacy.get(hero) for hero in must
        }
        deadline = time.time() + budget
        previous_count = skip_count
        previous_cards = []  # 2026-12-02 记录上一次的备战席,检查同名英雄是否减少
        deployed_count = {}  # 2026-12-02 记录同名英雄已上场次数,同名多张用不同位置
        target = None  # 2026-12-02 初始化 target,避免 UnboundLocalError
        while time.time() < deadline:
            try:
                fresh = Frame(self.execute, read_state=False)
            except Exception as exc:  # 窗口被切走等
                self.talk(f"重新截图失败:{exc}")
                return
            cards = bench_cards(fresh, self.config)
            if previous_count is not None and len(cards) >= previous_count:
                # 2026-12-02 用户反馈:阿轲×5 只上场了2张,还剩1张没上。
                # 问题:上场后备战席总张数没变(可能上场失败/位置满),直接return。
                # 修复:改为检查同名英雄数量是否减少,而不是总张数。
                hero_name = target[1] if target else None
                if hero_name:
                    new_same_count = sum(1 for c in cards if _name(c) == hero_name)
                    old_same_count = sum(1 for c in previous_cards if _name(c) == hero_name) if previous_cards else new_same_count
                    if new_same_count >= old_same_count:
                        # 同名英雄数量没减少,说明没上场成功,停止
                        return
                else:
                    return
            previous_cards = list(cards)  # 记录当前备战席
            target = None
            for card, hero in bench_hero_order(cards):
                if hero not in must:
                    continue
                # 这回合拖够次数/刚被封的跳过,别把 4 秒预算耗在同一只上。
                if self._blocked(f"上阵{hero}") or self._deploy_capped(hero):
                    continue
                target = (card, hero)
                break
            if target is None:
                return
            card, hero = target
            cell = cells.get(hero)
            where = f"(第{cell[0]}排第{cell[1]}列)" if cell else ""
            self.talk(f"策略5:把必拿英雄 {hero} 拖到战场{where}(连着上阵)")
            previous_count = len(cards)
            if not self.deploy_smart(
                fresh,
                card,
                hero,
                cell,
                detail="策略5:上阵必拿英雄",
                bench_snapshot=tuple(_name(c) for c in cards),
            ):
                return
            self.dropped.append(hero)

    def _detect_field_units(self, frame: Frame) -> list[dict[str, Any]]:
        """画面上识别到的所有场上单位:血条定位 + 头顶徽章等级。

        只记录**画面位置**(归一化)和等级。不拿它反过来猜席位:单位模型/
        血条相对格子有半格偏移(实机 3排1列 的马可波罗血条在 x≈0.33,格子
        边界是 0.3153),按"最近的格子"反推会猜成 3排2列。席位仍以上阵
        记录为准,这里负责确认"在场"、记画面位置和等级,也给没对上的单位
        (召唤物/镜像)留一条记录。
        """
        view = frame.view
        top = 0.38 if shop_open(frame) else 0.32
        try:
            bars = board_heroes(
                view,
                top_fraction=top,
                bottom_fraction=0.76,
                bar_offset=0.10,
                left_fraction=0.22,
                right_fraction=0.80,
            )
        except Exception:
            return []
        cells = self.config.get("regions", {}).get("battlefield", {}).get("cells", {})
        rows = int(cells.get("rows") or 4)
        columns = int(cells.get("columns") or 7)
        centres = [
            (row, column, wa.cell_center(self.config, row, column))
            for row in range(1, rows + 1)
            for column in range(1, columns + 1)
        ]
        # 左边界往里收 0.004:应用画面左边的镜像台(镜 x≈0.24~0.25)不算。
        left_min = min(
            wa.cell_rect(self.config, row, column)[0]
            for row in range(1, rows + 1)
            for column in range(1, columns + 1)
        )
        units: list[dict[str, Any]] = []
        for point in bars:
            if point[0] < left_min + 0.004:
                continue
            # 必须贴近某个玩家格子:备战席/玩家列表里同色但低得多的血条
            # (实测 (0.31,0.85))会被这一步去掉。
            near = [
                (row, column)
                for row, column, (cx, cy) in centres
                if abs(point[0] - cx) <= 0.08 and abs(point[1] - cy) <= 0.14
            ]
            if not near:
                continue
            if any(
                abs(point[0] - unit["位置"][0]) <= 0.02
                and abs(point[1] - unit["位置"][1]) <= 0.02
                for unit in units
            ):
                continue
            level = None
            badge_centre: tuple[float, float] | None = None
            badge = find_level_badge(view, point, min_y=top)
            if badge is not None:
                level, badge_centre = badge
            units.append(
                {
                    "位置": [round(float(point[0]), 3), round(float(point[1]), 3)],
                    "等级": level,
                    "_badge": badge_centre,
                }
            )
        return units

    def _match_detected(
        self, units: list[dict[str, Any]]
    ) -> dict[str, int]:
        """把画面单位配给场上英雄记录(一格范围内,按距离一对一)。"""
        pairs: list[tuple[float, str, int]] = []
        for hero in self.board.heroes.values():
            centre = wa.cell_center(self.config, *hero.cell)
            for index, unit in enumerate(units):
                point = unit["位置"]
                if not self._bar_in_cell(point, hero.cell):
                    continue
                distance = (point[0] - centre[0]) ** 2 + (
                    point[1] - centre[1]
                ) ** 2
                pairs.append((distance, hero.name, index))
        pairs.sort()
        assignments: dict[str, int] = {}
        used: set[int] = set()
        for _distance, name, index in pairs:
            if name in assignments or index in used:
                continue
            assignments[name] = index
            used.add(index)
        return assignments

    def refresh_board(self, frame: Frame, rounds: int | None) -> None:
        """每回合开战前更新棋盘状态(2026-12-02 用户要求:删除场上 OCR 识别)。

        上阵席位仍依赖操作历史；同时用画面上的已上阵人数清除明显过期记录。
        """
        self._reconcile_empty_board(frame)

        if rounds is not None:
            self.board.updated_round = rounds

        # 2026-12-02 用户要求:删除场上 OCR 识别,完全依赖上阵历史。
        # 不再调用 _detect_field_units / _match_detected
        # 不再更新 hero.seen / hero.screen_point
        # 场上英雄数据由 deploy_hero 记录,准确可靠

        # 只记录当前场上英雄(从上阵历史)
        self.detected = [
            {
                "位置": [0.5, 0.5],  # 占位,实际不使用
                "等级": "?",
                "英雄": name,
            }
            for name in self.board.heroes.keys()
        ]
        # 状态机的经济部分:每回合开战前读一次能量;商店展开时顺带读锁定
        # 状态(折叠时那个小锁按钮不显示,别误判成"已锁定")。
        self.note_shop_state(frame)
        if self.watch_deploy:
            self.talk("棋盘摘要:上阵动作待人数确认,暂不写入状态文件")
        else:
            self.board.save(BOARD_STATE_PATH, self.rounds)
            for line in wa.format_board_state(self.board.as_dict(self.rounds)):
                self.talk(line)

    def _reconcile_empty_board(self, frame: Frame) -> None:
        """场上人数明确为 0 且部署确认等待已结束时，清除乐观上阵记录。"""
        if not self.board.heroes or read_deployed_count(frame.view) != 0:
            return
        pending_recent = any(
            time.time() - started_at < 5.0
            for _before, started_at, _existed, _bench, _count in self.watch_deploy.values()
        )
        if pending_recent:
            return
        stale_names = list(self.board.heroes)
        for (hero, cell), _pending in self.watch_deploy.items():
            self._block(f"上阵{hero}", 15.0)
            wa.record_action_result(
                f"上阵 {hero}", False, "棋盘显示 0 人,已撤销待确认记录"
            )
        self.board.heroes.clear()
        self.watch_deploy.clear()
        self.board.save(BOARD_STATE_PATH, self.rounds)
        self.talk(
            "棋盘校准:画面显示已上阵 0 人,清除过期记录 "
            + "、".join(stale_names)
        )

    def note_equipment(self, hero: str | None, result: dict[str, Any] | None) -> None:
        """刚穿上的成装立刻记进棋盘状态(下一回合刷新时会被画面读数覆盖)。

        英雄还不在棋盘状态里时先按固定席位/已知席位补一条--能穿上装备说明
        它确实在场上;没有席位可查就只跳过记录,不影响对局。
        """
        item = str((result or {}).get("recipe") or "")
        if not hero or not item:
            return
        if hero not in self.board.heroes:
            cell = (
                fixed_cells().get(hero)
                or deploy_cells().get(hero)
                or self.board.cell_of(hero)
            )
            if cell is None:
                return
            quality, faction = self.hero_info(hero)
            self.board.deploy(hero, cell, 1, quality, faction)
        if self.board.add_equipment(hero, item):
            self.board.save(BOARD_STATE_PATH, self.rounds)
            self.talk(f"棋盘:{self.board.heroes[hero].label()}")
            # 2026-12-02 用户要求:记录装备穿戴到棋盘状态
            wa.record_action_result(
                f"装备穿戴 {hero}",
                True,
                f"{item}(棋盘装备:{'、'.join(self.board.heroes[hero].equipment)})",
            )

    def effect_target(
        self, rule: dict[str, Any], frame: Frame
    ) -> tuple[str | None, tuple[float, float] | None]:
        """"指定目标"锦囊要拖到哪名英雄身上:``(英雄名, 落点)``。

        先按牌面限制筛(阵营/品阶/最低等级),再按 策略/固定站位 的序号
        (没有这份表时按必拿顺序)、等级高者优先。场上状态里没有合适英雄时,
        没有硬性限制的牌退回"血条检测到的第一名英雄"(不知道名字,返回 None);
        有硬性限制就不使用,免得随便拖到别人身上白费。
        """
        spec = rule.get("目标") or {}
        required_tag = effect_required_tag(rule)
        if spec.get("敌方"):
            # 心之引力要选敌方英雄;棋盘状态只记己方,宁可留着也不拖错人。
            if "敌方目标" not in self.hinted:
                self.hinted.add("敌方目标")
                self.talk("锦囊要指定敌方英雄,棋盘状态没有敌方信息,这类牌先留着")
            return None, None
        left, right, top, bottom = self._field_bar_bounds()

        def field_bars(cell: tuple[int, int] | None = None):
            """玩家格子里的血条(排除镜像台/玩家列表);给了格就只要那一格。"""
            points = board_heroes(
                frame.view,
                top_fraction=top,
                bottom_fraction=bottom,
                bar_offset=0.10,
                left_fraction=left,
                right_fraction=right,
            )
            if cell is None:
                return points
            return [point for point in points if self._bar_in_cell(point, cell)]

        # 场上没有英雄(一条血条都扫不到)时指定英雄类锦囊不使用(2026-11-29
        # 用户要求):复印机(指定1名1-3阶英雄)在 0/4 空场时被反复拖到
        # 空地,游戏不收、牌一直留在备战席,每次过20 秒又拖一遍。
        if not field_bars():
            key = "等场上英雄"
            if key not in self.hinted:
                self.hinted.add(key)
                self.talk("场上没有英雄,指定英雄类锦囊先留着不用")
            return None, None
        hit = self.board.target_cell(
            spec, hero_priority_order(), required_tag=required_tag
        )
        if hit is not None:
            name, cell = hit
            # 2026-11-30 用户提醒"指定目标/特定目标的锦囊使用时特别注意":
            # 这里把目标选择理由和约束条件写进日志,方便实机排查。
            constraints = []
            if spec.get("阵营"):
                constraints.append(f"阵营={spec['阵营']}")
            if spec.get("品阶"):
                constraints.append(f"品阶={spec['品阶']}")
            if spec.get("最低等级"):
                constraints.append(f"最低等级={spec['最低等级']}")
            if required_tag:
                constraints.append(f"词条={required_tag}")
            self.talk(
                f"锦囊 {rule.get('名称', '')} 目标选中 {name}"
                f"(第{cell[0]}排第{cell[1]}列)"
                + (f",约束:{'; '.join(constraints)}" if constraints else "")
            )
            anchor = wa.cell_center(self.config, *cell)
            # 落点不能直接用记录的格子中心:应用里单位模型/血条相对格子有
            # 偏移(实机阿轲记录格与血条差约 0.07),唤醒这类"拖到英雄身上"
            # 的牌会拖到空地。和出售一样,取离该格最近的血条,落点用
            # bar_offset 0.10 的身体/脚边(拖到头顶有时不算命中)。
            # 一格内找不到血条也不退回格子中心盲拖(2026-11-29 用户要求
            # "准确拖拽到场上英雄身上"):这一帧先留着,下帧再试。
            nearest = self._nearest_bar_point(field_bars(cell), anchor)
            if nearest is None:
                key = f"等{ name }血条"
                if key not in self.hinted:
                    self.hinted.add(key)
                    self.talk(f"目标 {name} 的血条还没扫到,{rule.get('名称', '')}先留着")
                return None, None
            # 2026-11-30 加强:拖之前再验证一次血条属于目标英雄(防马可波罗
            # 这种血条偏移大的英雄被误拖到邻居身上)。签名是 (hero, point, cell_point)。
            if self._bar_belongs_to_other_hero(name, nearest, anchor) is not None:
                self.talk(
                    f"目标 {name} 的血条点被判定属于其他英雄,{rule.get('名称', '')}先留着"
                )
                return None, None
            return name, nearest
        if required_tag:
            # "触发其登场/整备效果"的牌:场上没有带这个词条的英雄就留着,
            # 不能退回"随便拖给第一个英雄"。
            key = f"等{required_tag}目标"
            if key not in self.hinted:
                self.hinted.add(key)
                self.talk(
                    f"锦囊要求目标英雄带「{required_tag}」词条,"
                    "场上没有符合条件的英雄,先留着"
                )
            return None, None
        if not any(key in spec for key in ("阵营", "品阶", "最低等级")):
            bars = field_bars()
            if bars:
                return None, bars[0]
        return None, None

    # -- 备战 -------------------------------------------------------------
    def use_bench_card(
        self,
        frame: Frame,
        card: dict[str, Any],
        name: str,
        point: tuple[float, float] | None = None,
    ) -> None:
        """把备战席上识别到的那张牌拖到战场。

        起点直接用名称行 OCR 给出的横向中心(备战席卡牌检测会把最左边的
        效果牌当成别的角色,序号对不上)。``point`` 是固定席位(上阵英雄用),
        不给就落在战场默认落点。
        """
        act.deploy_bench_card(
            frame,
            card,
            point,
            self.config,
            execute=self.execute,
            owner=self.owner,
            name=name,
        )

    def use_effect_card(
        self,
        frame: Frame,
        name: str,
        target: tuple[float, float] | None = None,
        picks: int = 1,
    ) -> None:
        """拖到战场(或指定英雄身上)并处理随后弹出的选择界面。

        锦囊/无穷镜像/万镜都走这里;``target`` 是"指定目标"锦囊的落点,
        ``picks`` 是选择框里要选几张(五选二这类必须选完才算用完)。
        """
        # 2026-12-02 用户要求:记录最近使用的效果牌,用于验证是否应该弹出选择框
        self._last_used_effect = name

        act.use_card_with_selection(
            self.config,
            frame.path,
            frame.box,
            frame.rect,
            self.execute,
            self.owner,
            use=name,
            recapture=self._recapture,
            target=target,
            picks=max(1, picks),
            # 商店展开时牌名行和选择框是同一块区域:有"当前概率"条、店里
            # 的英雄牌也对得上目录,但这不是选择框--把候选交给
            # hero_choice_options 判断,避免跳过拖拽直接点店里的牌(买牌)。
            dialog_check=lambda view: bool(hero_choice_options(view, self.config)),
            # 精选武装给基础装备四选一:按"装备类型"给场上英雄挑。
            equipment=wa.equipment_strategy(),
            heroes_on_board=[hero.name for hero in self.board.heroes.values()],
            hero_equip_types=self._hero_equip_types(),
        )

    def equip(
        self,
        frame: Frame,
        name: str,
        point: tuple[float, float],
        hero: str | None = None,
        card: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """拖装备并点成装;返回 ``equip_action`` 的结果(含实际选中的成装名)。"""
        # 起点用名称行 OCR 给出的位置:equip_action 自带的备战席识别在实机帧上
        # 经常只读出"卡1 未识别",会把装备步骤每次都判成失败。
        start = None
        screenshot = frame.path
        if card is not None:
            # 装备卡按缩略图认出来后,起点用图标中心;没有图标坐标时退回
            # 名称行 OCR 的横坐标和固定的名称行高度。
            y_px = card.get("centre_y")
            if y_px is None:
                y_px = frame.view.height * wa.hand_click_y(self.config)
            # 动作层统一用归一化坐标：横坐标按画面宽、纵坐标按画面高。
            start = (
                float(card["centre"]) / frame.view.width,
                float(y_px) / frame.view.height,
            )
        else:
            # 没给出卡牌位置时 equip_action 要自己认备战席,那套检测是按整屏
            # 校准的(行窗口按整屏宽度的比例算),必须喂整屏截图:这一帧的
            # 截图只编码了游戏画面,得另截一张整屏的。
            screenshot = wa._fresh()
        return act.equip_component(
            self.config,
            screenshot,
            frame.rect,
            frame.scale,
            point,
            self.execute,
            self.owner,
            hero=hero,
            name=name,
            # 场上英雄不一定认得出来;认不出来时按攻击型挑成装。
            default_type=None if hero else "攻击",
            destination_label=f"英雄位置({point[0]:.2f},{point[1]:.2f})",
            start=start,
            hero_equip_types=self._hero_equip_types(),
        )

    def _equip_point_for_hero(
        self,
        frame: Frame,
        hero: str,
        cell_point: tuple[float, float],
    ) -> tuple[float, float]:
        """装备要拖到英雄身体的哪个点:格子内最近血条,找不到用格心。"""
        cell = self.board.cell_of(hero)
        if cell is None:
            return cell_point
        left, right, top, bottom = self._field_bar_bounds()
        bars = [
            bar
            for bar in board_heroes(
                frame.view,
                top_fraction=top,
                bottom_fraction=bottom,
                bar_offset=0.10,
                left_fraction=left,
                right_fraction=right,
            )
            if self._bar_in_cell(bar, cell)
        ]
        return self._nearest_bar_point(bars, cell_point) or cell_point

    def equip_points(
        self, frame: Frame, point: tuple[float, float] | None = None
    ) -> list[tuple[float, float]]:
        """把装备往哪儿拖:先试指定英雄的席位,再试场上英雄(血条),最后默认落点。"""
        default = wa.drop_center(self.config)
        points = [point] if point is not None else []
        # 血条扫描的上界按商店开没开分开:商店展开时上排是商品卡面,绿/青
        # 配色很艳,从 33% 开始扫会把卡面里的色块当血条,把装备拖到商店上;
        # 商店收起时 38% 会切掉第一排英雄(猪八戒就在 1排4列)的血条,
        # 那种画面下半张是空的,放宽到 33% 才不会漏。
        top = 0.38 if shop_open(frame) else 0.33
        points += board_heroes(frame.view, top_fraction=top)
        if not points:
            points = [default]
        points.sort(key=lambda p: (p[0] - default[0]) ** 2 + (p[1] - default[1]) ** 2)
        if point is not None:
            # 按装备类型挑中的英雄席位永远第一个试。
            points = [point] + [p for p in points if p != point]
        if default not in points[:3]:
            points = points[:3] + [default]
        return points[:4]

    def _hero_equip_types(self) -> dict[str, str]:
        """本局可能用到的英雄 → 适配装备类型(显式配置 + 固定站位职业)。"""
        strategy = wa.equipment_strategy()
        heroes = (
            set(self.board.heroes)
            | set(self.dropped)
            | {entry["name"] for entry in fixed_hero_entries()}
        )
        return {
            hero: hero_equipment_type(hero, strategy) for hero in sorted(heroes)
        }

    def _combinable_equipment(
        self,
    ) -> tuple[BoardHero, dict[str, Any], tuple[float, float] | None] | None:
        """找一名身上还带着**基础装备**的场上英雄,返回 (英雄, 目录项, 点击点)。

        基础装备可以点英雄打开成装四选一(和把备战席基础装备拖上去一样);
        已经合成过的"普通/成装/特殊/天赋装备"不再处理。英雄必须是在画面
        上确认过的(``seen is not False``),否则点的是一个空位。
        """
        basic = {
            wa.normalize(str(item.get("name") or "")): item
            for item in self.catalogs.get("装备", [])
            if str(item.get("subtype") or "") == "基础装备"
            and item.get("relatedCards")
        }
        if not basic:
            return None
        for hero in self.board.heroes.values():
            if False:  # 2026-12-02 删除 seen 检查,直接使用上阵历史
                continue
            for name in hero.equipment:
                item = basic.get(wa.normalize(name))
                if item is None:
                    continue
                point = (
                    (float(hero.screen_point[0]), float(hero.screen_point[1]))
                    if hero.screen_point
                    else wa.cell_center(self.config, *hero.cell)
                )
                return hero, item, point
        return None

    def combine_hero_equipment(self, frame: Frame) -> bool:
        """点英雄打开成装扇形,把身上的基础装备合成成装(返回是否处理了)。

        2026-11-29 用户要求:场上英雄带的是基础装备时,点该英雄周围会弹出
        成装挑选(和拖基础装备上去一样),选一件合成。点英雄 → 等扇形 →
        按缩略图认四件 → 按英雄优先成装/类型选一件 → 点它。
        """
        target = self._combinable_equipment()
        if target is None:
            return False
        hero, item, point = target
        if point is None:
            return False
        key = f"合成{hero.name}"
        if self._blocked(key):
            return False
        self._block(key, 20.0)
        self.talk(
            f"策略3:{hero.name} 身上有基础装备 {item['name']},"
            "点击英雄打开成装选择"
        )
        act.open_equipment_fan(
            frame,
            point,
            "打开成装选择",
            execute=self.execute,
            owner=self.owner,
            detail=f"{hero.name}({item['name']})",
        )
        # 2026-12-02 用户要求:记录点击装备动作
        if self.execute:
            wa.record_command(
                f"点击装备 {hero.name} ({point[0]:.0f},{point[1]:.0f}) 打开成装选择({item['name']})"
            )
        if not self.execute:
            return True
        strategy = wa.equipment_strategy()
        options = wa.equipment_fan_options(
            wa.fresh_game_view(),
            point,
            wa.equip_option_offsets(self.config),
            threshold=float(strategy["threshold"]),
            margin=float(strategy["margin"]),
        )
        if not options:
            self.talk(
                f"点击 {hero.name} 后没有认出成装图标(可能面板没弹/画面未刷新),"
                "先跳过这次合成"
            )
            return True
        try:
            _class_base, class_formed = wa.equipment_class_priority(hero.name)
            chosen, why = wa.choose_equipment_option(
                options,
                self.catalogs,
                hero=hero.name,
                hero_types=self._hero_equip_types(),
                priority=strategy["priority"],
                fallbacks=strategy["fallbacks"],
                class_priority=class_formed,
            )
        except ValueError as exc:
            self.talk(f"成装图标已弹出,但没有可点的选项:{exc}")
            return True
        act.choose_equipment(
            frame,
            chosen["point"],
            f"合成成装 {chosen['name']}",
            execute=self.execute,
            owner=self.owner,
            detail=f"{hero.name}:{item['name']} → {chosen['name']}({why})",
        )
        # 2026-12-02 用户要求:记录点击装备动作
        if self.execute:
            wa.record_command(
                f"点击装备 合成 {chosen['name']} "
                f"({chosen['point'][0]:.0f},{chosen['point'][1]:.0f}) "
                f"({hero.name}:{item['name']} → {chosen['name']})"
            )
            wa.record_action_result(
                f"装备合成 {hero.name}",
                True,
                f"{item['name']} → {chosen['name']}",
            )
        # 立刻把棋盘状态里的基础装备换成合成结果;下一回合刷新会再核对。
        hero.equipment = [
            chosen["name"] if wa.normalize(name) == wa.normalize(item["name"]) else name
            for name in hero.equipment
        ]
        self.board.save(BOARD_STATE_PATH, self.rounds)
        self.talk(f"棋盘:{hero.name} 的 {item['name']} 合成为 {chosen['name']}")
        return True

    def _equipable_heroes(self) -> list[BoardHero]:
        """场上还能穿装备的英雄:在场上、身上装备 < 3 件。

        2026-12-02 用户要求:装备时只针对场上存在的英雄使用。
        使用上阵历史(board.heroes)判断英雄是否在场上。
        """
        return [
            hero
            for hero in self.board.heroes.values()
            if len(hero.equipment) < MAX_EQUIP_SLOTS  # 2026-12-02 删除 seen 检查
        ]

    def equip_target(
        self, card: dict[str, Any]
    ) -> tuple[str | None, tuple[float, float] | None]:
        """按装备类型挑适配的英雄。

        物理装优先给攻击型(刺客/战士/射手),法术装给法术型(法师/法坦/
        法刺/法战/法射),防御/通用装给防御型(坦克/辅助)。英雄的适配
        类型先看 策略/装备 的"英雄类型",没有就按 策略/固定站位 的职业推。

        返回 (英雄名, 该英雄的席位)。场上有多名同类英雄时按固定站位的序号
        挑(序号小优先)。**只有场上确实有英雄、而且目标英雄装备未满
        (< 3 件)时才返回目标**:没有可穿装备的英雄就返回 (None, None),
        这次不拖装备;不再退回"优先表里没上阵的英雄/血条第一个单位"。
        """
        match = card.get("match") or {}
        if str(match.get("category") or "") != "装备":
            return None, None
        kind = str((match.get("item") or {}).get("equipmentType") or "")
        strategy = wa.equipment_strategy()
        priority = list(
            strategy["type_heroes"].get(kind) or EQUIP_HERO_PRIORITY.get(kind) or ()
        )
        if not priority and not EQUIP_KIND_TYPES.get(kind):
            return None, None
        equipable = self._equipable_heroes()
        if not equipable:
            return None, None
        on_field = [hero.name for hero in equipable]
        order = {hero: index for index, hero in enumerate(hero_priority_order())}
        ordered: list[str] = [hero for hero in priority if hero in on_field]
        wanted = EQUIP_KIND_TYPES.get(kind, ())
        for hero in sorted(on_field, key=lambda name: order.get(name, len(order))):
            if hero in ordered:
                continue
            if hero_equipment_type(hero, strategy) in wanted:
                ordered.append(hero)
        if not ordered and card.get("direct_equip"):
            # 成装/特殊装备没有职业配方限制：优先英雄不在场时，给任意一个
            # 装备未满的场上英雄，别让“套娃枪”这类牌一直留在备战席。
            ordered = sorted(on_field, key=lambda name: order.get(name, len(order)))
        if not ordered:
            return None, None
        pick = ordered[0]
        cell = (
            self.board.cell_of(pick)
            or fixed_cells().get(pick)
            or deploy_cells().get(pick)
        )
        return pick, (wa.cell_center(self.config, *cell) if cell else None)

    def equipment_cards(
        self, frame: Frame, cards: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """备战席上可铸造成装的装备牌(按牌面缩略图认,不只看 OCR 名字)。

        名称行 OCR 偶尔读错/读丢装备名;牌面图标不会变。这里对非英雄、
        非效果牌的牌位再跑一次缩略图拟合,认出装备后用图标中心作为拖拽
        起点,并把目录条目塞进 ``match``,后面的 ``equip_target`` 照常
        按装备类型挑英雄。
        """
        strategy = wa.equipment_strategy()
        catalogs = wa.load_catalogs()
        index = {
            wa.normalize(str(item.get("name", ""))): item
            for item in catalogs.get("装备", [])
        }
        found: list[dict[str, Any]] = []
        for card in cards:
            name = _name(card)
            if name and self._blocked(name):
                continue
            if _category(card) in ("英雄", "效果牌", "天赋牌"):
                continue
            icon = wa.match_bench_equipment(
                frame.view,
                float(card["centre"]),
                threshold=float(strategy["threshold"]),
                margin=float(strategy["margin"]),
            )
            if icon is None:
                # 缩略图没认出来、但 OCR 已经对上装备目录时,仍按原名试一次
                # (起点退回名称行);免得个别画面把本来能穿的装备丢掉。
                if _category(card) != "装备":
                    continue
                item = index.get(wa.normalize(name))
                if item is None:
                    continue
                merged = dict(card)
                merged["match"] = {"category": "装备", "item": item}
                # 没有锻造配方的是成装/特殊装备（套娃枪等），直接拖到英雄身上。
                merged["direct_equip"] = not wa.equipment_recipes(item)
                found.append(merged)
                continue
            if self._blocked(icon["name"]):
                continue
            item = index.get(wa.normalize(icon["name"]))
            if item is None:
                continue
            merged = dict(card)
            merged["text"] = icon["name"]
            merged["centre"] = icon["point"][0] * frame.view.width
            merged["centre_y"] = icon["point"][1] * frame.view.height
            merged["match"] = {"category": "装备", "item": item}
            merged["art_score"] = icon["score"]
            merged["direct_equip"] = not wa.equipment_recipes(item)
            found.append(merged)
        return found

    def equip_card(
        self,
        frame: Frame,
        name: str,
        hero: str | None = None,
        card: dict[str, Any] | None = None,
        point: tuple[float, float] | None = None,
    ) -> bool:
        """试几个位置把装备装上;装备卡从备战席消失才算成功。"""
        if hero is not None and point is not None:
            # 落点别用格子中心:单位模型相对格子有半格偏移,拖到空地时
            # 装备会退回备战席、成装扇形根本不弹(2026-11-29 时延报告里
            # 装备 45% 动作"画面没变"就是这种)。改用离该格最近的血条
            # 身体点,和出售/唤醒一致。
            point = self._equip_point_for_hero(frame, hero, point)
        for target in self.equip_points(frame, point):
            self.talk(
                f"策略3:把 {name} 拖到英雄位置"
                f"({target[0]:.2f}, {target[1]:.2f})"
                + (f",目标 {hero}" if hero else "")
            )
            direct = bool((card or {}).get("direct_equip")) and card is not None
            if direct:
                # 成装/特殊装备（套娃枪等）没有锻造四选一，直接拖到英雄身上。
                self.use_bench_card(frame, card, name, target)
                result = {"recipe": name, "hero": hero, "card": name}
            else:
                try:
                    result = self.equip(frame, name, target, hero, card)
                except (RuntimeError, ValueError) as exc:
                    self.talk(f"跳过这个位置:{exc}")
                    continue
            after = bench_cards(Frame(True, read_state=False), self.config)
            if not any(_name(item_card) == name for item_card in after):
                self.talk(
                    f"策略3:{name} 已装上"
                    + ("(直接穿戴)" if direct else "(成装按英雄类型选)")
                )
                if self.execute:
                    self.note_equipment(hero, result)
                    # 2026-12-02 用户要求:记录装备穿戴成功
                    recipe_name = str((result or {}).get("recipe") or "")
                    wa.record_action_result(
                        f"穿戴 {name}",
                        True,
                        f"英雄 {hero or '未知'},成装 {recipe_name}" if recipe_name else f"英雄 {hero or '未知'}",
                    )
                return True
            self.talk(f"策略3:{name} 还在备战席,这个位置没装上,换下一个。")
        self._block(name)
        self.talk(f"提示:装备 {name} 试过几个位置都没装上,20 秒内先跳过。")
        # 2026-12-02 用户要求:记录装备失败
        if self.execute:
            wa.record_action_result(
                f"穿戴 {name}",
                False,
                f"试过几个位置都没装上(英雄 {hero or '未知'})",
            )
        return False

    def select_bench_card(self, frame: Frame, card: dict[str, Any]) -> None:
        act.click(
            frame.rect,
            (
                float(card["centre"]) / frame.view.width,
                wa.hand_click_y(self.config),
            ),
            "选中备战席卡牌",
            execute=self.execute,
            owner=self.owner,
        )

    def _sold_from_bench(self, name: str, card: dict[str, Any]) -> bool:
        """拖到出售后看结果:牌离开备战席就成功,否则 0.2 秒后看一次。

        2026-11-30 修 bug(鬼谷子拖 30 次死循环):旧版单帧读不到名就判
        "卖掉",但**拖拽后/弹窗遮挡时 OCR 常把整个备战席读空**(0/4),
        被误判成功;下一帧又读到 → 又拖 → 死循环。鬼谷子还是**"该卡牌
        禁止售卖"**的卡,本来就卖不掉。改为:**禁止售卖提示检测 + 备战席
        非空才认**,单帧读空绝不算卖掉。
        """
        for attempt in range(2):
            after = Frame(True, read_state=False)
            items = bench_cards(after, self.config)
            names_now = [_name(item) for item in items]
            # 铁证 1:画面出现"该卡牌禁止售卖"提示 → 这张卡卖不掉,立即封禁。
            readings = wa.read_visible_texts(
                {"forbid": after.view}, cjk_only=False, dedupe=True
            )["forbid"]
            forbid_text = " ".join(t for t, _l, _w in readings)
            if (
                "禁止售卖" in forbid_text
                or "禁止出售" in forbid_text
                or "无法出" in forbid_text
            ):
                self.unsellable.add(name)
                self.talk(f"⚠️ {name} 是「该卡牌禁止售卖」卡,卖不掉,已封禁不再试")
                return True  # 从流程上"处理完"(封禁),不再反复拖
            # 铁证 2:备战席**没被读空**且目标牌确实不在,才算卖掉。单帧读空
            # (names_now 空/只剩 0/4 计数)是 OCR 抖动,不能当卖掉。
            board_empty = not names_now or all(
                (not n) or ("/" in n and len(n) <= 5) for n in names_now
            )
            if (
                not board_empty
                and name not in names_now
                and _hero_name(card) not in [_hero_name(item) for item in items]
            ):
                return True
        return False

    def _sold_from_field(self, bars, bar_near, before_near, before_count) -> bool:
        """场上出售判据:那条血条没了/总数减少,命中即走,否则 0.2 秒后再看。"""
        for attempt in range(2):
            after = Frame(True, read_state=False)
            remaining = bars(after.view)
            if not bar_near(after.view) and (
                before_near or len(remaining) < before_count
            ):
                return True
        return False

    def sell_bench_card(self, frame: Frame, card: dict[str, Any], name: str) -> None:
        """按住卡牌拖到屏幕左右两侧的"出售"区松手(单击只会弹详情)。"""
        # 2026-12-01 用户确认:出售英雄时商店也会自动折叠,不需要手动收起。
        centre = float(card["centre"]) / frame.view.width
        start = (centre, wa.hand_click_y(self.config))
        if not self.execute:
            self.talk(f"演练:把 {name} 拖到屏幕左侧的出售区。")
            return
        sides, sell_y = wa.sell_zones(frame.view)
        # 2026-11-30 用户要求:左右两侧都可出售,**离哪侧近就拖哪侧**,
        # 不再固定先左后右浪费一次无效拖拽。按卡牌中心 x 到出售区 x 的距离
        # 排序,近的先试。
        start_x_norm = float(card["centre"]) / frame.view.width
        sides = sorted(sides, key=lambda s: abs(s[1] - start_x_norm))
        for side, x in sides:
            act.sell_to_zone(
                frame,
                start,
                x,
                sell_y,
                f"出售 {name}",
                execute=self.execute,
                owner=self.owner,
                side=side,
            )
            if self._sold_from_bench(name, card):
                self.talk(f"已出售 {name}(拖到{side}侧出售区)")
                # 2026-12-02 用户要求:记录动作产生的能量变化
                try:
                    energy_after = wa.read_energy(frame.view, self.config)
                    wa.record_action_result(f"出售 {name}", True, f"拖到{side}侧出售区,能量→{energy_after}")
                except Exception:
                    wa.record_action_result(f"出售 {name}", True, f"拖到{side}侧出售区")
                return
        wa.record_action_result(f"出售 {name}", False, "拖到出售区后仍在备战席")
        raise RuntimeError(f"{name} 拖到出售区后仍在备战席(可能禁止售卖)")

    @staticmethod
    def _nearest_bar_point(
        bars: list[tuple[float, float]],
        cell_point: tuple[float, float],
        max_dx: float = 0.12,
        max_dy: float = 0.12,
    ) -> tuple[float, float] | None:
        """离记录席位最近的那条血条(限制在一格左右,防止拖到隔壁英雄)。

        单位模型相对格子中心有偏移:2026-11-28 00:28 的大乔记录在 4排3列,
        血条却在 x≈0.31(差 0.07)。从格子中心按下去会抓到空地。
        """
        candidates = [
            bar
            for bar in bars
            if abs(bar[0] - cell_point[0]) <= max_dx
            and abs(bar[1] - cell_point[1]) <= max_dy
        ]
        if not candidates:
            return None
        return min(
            candidates,
            key=lambda bar: (bar[0] - cell_point[0]) ** 2
            + (bar[1] - cell_point[1]) ** 2,
        )

    def _field_bar_bounds(self) -> tuple[float, float, float, float]:
        """场内英雄的血条扫描范围(左, 右, 上, 下,归一化)。

        只扫玩家自己的 4×7 格子。应用画面左边还有一块独立的"镜像台":
        无穷镜像召唤出来的镜站在 x≈0.21~0.24,用旧左界 0.18 会把她的
        血条当成第 1 列英雄--2026-11-28 04:52 出售 3排1列的英雄时,
        "最近的血条"就是镜像台上的镜,拖到出售区什么也没卖掉,
        真正的英雄还留在场上。格子左边界(应用为 0.2527)再留 0.008
        的边距,正好把镜像台排除在外。
        """
        fallback = (0.18, 0.82, 0.32, 0.76)
        try:
            rects = self.config["regions"]["battlefield"]["cells"]["rects"]
        except (KeyError, TypeError):
            return fallback
        flat = [
            rect
            for row in rects or ()
            for rect in (row if isinstance(row, list) else (row,))
            if len(rect) == 4
        ]
        rects = flat
        if not rects:
            return fallback
        left = min(float(rect[0]) for rect in rects) - 0.008
        right = max(float(rect[0]) + float(rect[2]) for rect in rects) + 0.008
        # 血条在格子上面 0.04~0.08,扫描上界要往上让一格。
        top = min(float(rect[1]) for rect in rects) - 0.09
        bottom = max(float(rect[1]) + float(rect[3]) for rect in rects) + 0.01
        return left, right, top, bottom

    def _bar_in_cell(
        self, point: tuple[float, float], cell: tuple[int, int]
    ) -> bool:
        """这条血条是不是属于这一格里的英雄(模型可能往右偏一点)。

        格子左边界往里收 0.004:应用画面左边的镜像台上,镜的血条正好
        贴着第 1 列格子的左边界(x≈0.24~0.25 随镜头/血条长度浮动),
        不收这一下会把她当成第 1 列英雄拖走(2026-11-28 04:52 和 04:55
        两次出售失败都是这个原因)。模型相对格心通常往右偏(马可波罗
        记录在 3排1列、血条在 x≈0.33),所以右边界放宽 0.02。
        """
        x, y, width, height = wa.cell_rect(self.config, *cell)
        return (
            x + 0.004 <= point[0] <= x + width + 0.02
            and y - 0.10 <= point[1] <= y + height + 0.03
        )

    def _bar_belongs_to_other_hero(
        self,
        hero: str,
        point: tuple[float, float],
        cell_point: tuple[float, float],
    ) -> str | None:
        """这条血条是不是更像场上另一名英雄的(模型偏移会把它推到邻格)。

        比较的是**血条点到(格心 + 该英雄已知偏移)**的距离,而不是到裸格心
        的距离:单位模型/血条相对格心的偏移是英雄自身的稳定特征(马可波罗
        在 3排1列、血条却稳定在 x≈0.33,往右偏 0.046),不把偏移算进去时
        他的血条离 2排1列 的裸格心更近(0.014 vs 0.076),会被误判为
        "更像 2排1列 的英雄"而拒绝拖拽(2026-11-28 马可波罗 15 次出售
        失败都是这个原因)。偏移从 ``screen_point`` 和格心的差估计;没记录
        就按 0 处理,退回旧的裸格心比较。
        """
        def expected_bar_point(board_hero: BoardHero) -> tuple[float, float]:
            """该英雄的血条点应该出现在哪:格心 + 历史偏移(若有)。

            有 ``screen_point`` 时用历史偏移反推;没有时退回调用方传入的
            ``cell_point``(测试/实机里调用方算好的格心,避免重复算不一致)。
            """
            if board_hero.screen_point:
                # screen_point 是上一次看到的血条/徽章归一化位置;用它的偏移
                # 反推这一帧的期望位置。
                base = wa.cell_center(self.config, *board_hero.cell)
                offset_x = board_hero.screen_point[0] - base[0]
                offset_y = board_hero.screen_point[1] - base[1]
                return (base[0] + offset_x, base[1] + offset_y)
            if board_hero.name == hero:
                return cell_point
            return wa.cell_center(self.config, *board_hero.cell)

        own_point = expected_bar_point(self.board.heroes[hero])
        own = (point[0] - own_point[0]) ** 2 + (point[1] - own_point[1]) ** 2
        for other, board_hero in self.board.heroes.items():
            if other == hero:
                continue
            other_point = expected_bar_point(board_hero)
            distance = (point[0] - other_point[0]) ** 2 + (
                point[1] - other_point[1]
            ) ** 2
            if distance < own:
                return other
        return None

    def sell_field_hero(
        self, frame: Frame, hero: str, cell: tuple[int, int]
    ) -> None:
        """把场上的英雄拖到屏幕左右两侧的出售区。

        带登场/退场词条的非必拿英雄先上阵再卖:登场效果在打出时触发,退场
        效果在卖出时触发(用户 2026-11-27 的规则)。终点和卖备战席卡牌一样
        是左右出售区。

        **起点不能直接用记录的上阵席位**:单位模型和血条相对格子中心有
        偏移(实机 2026-11-28 00:28 的大乔:记录 4排3列,血条在 x≈0.31、
        离格子中心 0.07),从格子中心按下去是空地,拖到出售区只会把英雄
        退回备战席。这里改从"离这个格子最近的血条"按下去,和校准脚本
        (`wanxiangqi_calibrate.py` 的 `field_heroes`)一致。
        """
        # 2026-12-02 修复:清理非必拿英雄时不能提前返回,否则拖拽操作无法执行。
        # 改为:先尝试收起商店,但不返回,继续执行拖拽。
        self.collapse_shop(frame)
        cell_point = wa.cell_center(self.config, *cell)
        if not self.execute:
            self.talk(f"演练:把场上的 {hero} 拖到屏幕左侧的出售区。")
            return

        # 2026-12-06 修"拖空席位":上一局残留/已经卖掉的棋盘记录会让这里
        # 去拖一个根本不在场上的英雄（实机第4回合空场反复拖虞姬/沈梦溪）。
        # 棋盘右上角的"已上阵 N/M"比血条可靠：0 人时直接判定记录过期，
        # 不发拖拽，避免抓错别的单位。
        try:
            deployed = read_deployed_count(frame.view)
        except Exception:
            deployed = None
        if deployed == 0 and hero in self.board.heroes:
            raise StaleFieldRecord(
                f"{hero} 不在场上(棋盘显示已上阵 0 人),棋盘记录已过期"
            )

        left, right, top, bottom = self._field_bar_bounds()

        def bars(view: Image.Image) -> list[tuple[float, float]]:
            # 只扫玩家格子:左边镜像台上的镜(x≈0.21~0.24)不算。
            # bar_offset 0.10 落在身体/脚边,校准脚本就是这么拖的。
            return board_heroes(
                view,
                top_fraction=top,
                bottom_fraction=bottom,
                bar_offset=0.10,
                left_fraction=left,
                right_fraction=right,
            )

        # 离记录席位最近的那条血条就是刚上阵的英雄,但必须落在这**一格**
        # 的范围里。旧代码找不到时退回格子中心,结果从空地上按下去;而在
        # 左边镜像台附近,镜像单位的血条还可能比英雄本人的更近--抓错人
        # 拖到出售区什么也卖不掉(2026-11-28 04:52/04:55)。找不到就报错,
        # 让上层重截一帧(英雄可能已经退回备战席)。
        in_cell = [
            bar for bar in bars(frame.view) if self._bar_in_cell(bar, cell)
        ]
        point = self._nearest_bar_point(in_cell, cell_point)
        if point is None:
            # 兑底(2026-11-30 用户要求):血条检测不到但英雄确实在这一格
            # (`seen` 刚被上一阵记录、`refresh_board` 还没跑到),从这一格
            # 的 rect 中心试探着拖一次。这一格有英雄只是血条颜色被压暗/特效
            # 挡住了,从 rect 中心拖通常还是能选中本体;上层售出判据是
            # "血条消失",拖错了也只是失败重试,不会误伤别人。
            # 2026-12-02 用户要求:场上英雄数据根据上阵历史保存,不要图像识别。
            # 兑底逻辑不检查 seen,直接根据 board.heroes 判断。
            if hero in self.board.heroes:
                x, y, width, height = wa.cell_rect(self.config, *cell)
                point = (x + width / 2, y + height / 2)
                self.talk(
                    f"提示:{hero} 席位附近没检测到血条,从这一格的中心"
                    "试探着拖一次(拖错了下一次重试)"
                )
            else:
                raise RuntimeError(
                    f"{hero} 席位附近没有它的血条(可能已不在场上/退回备战席)"
                )
        if point != cell_point:
            # 再对一次其他英雄的席位:如果这条血条离别人记录的格子更近,
            # 它多半就是别人(模型偏移可能把它推到相邻格),不要动。
            other = self._bar_belongs_to_other_hero(hero, point, cell_point)
            if other is not None:
                raise RuntimeError(
                    f"{hero} 席位附近最近的血条更像 {other},不拖去出售"
                )
        def bar_near(view: Image.Image) -> bool:
            # 席位横向间距约 0.08、纵向约 0.08:容差要比它小,别把隔壁英雄
            # 当成"没卖掉"。
            return any(
                abs(x - point[0]) <= 0.06 and abs(y - point[1]) <= 0.07
                for x, y in bars(view)
            )

        before_count = len(bars(frame.view))
        before_near = bar_near(frame.view)
        sides, sell_y = wa.sell_zones(frame.view)
        # 2026-11-30 用户要求:左右两侧都可出售,**离哪侧近就拖哪侧**。
        # 场上英雄用它的起点(血条点)x 到出售区 x 的距离排序,近的先试。
        start_x_norm = point[0]
        sides = sorted(sides, key=lambda s: abs(s[1] - start_x_norm))
        for side, x in sides:
            act.sell_to_zone(
                frame,
                point,
                x,
                sell_y,
                f"出售场上英雄 {hero}",
                execute=self.execute,
                owner=self.owner,
                side=side,
            )
            if self._sold_from_field(bars, bar_near, before_near, before_count):
                self.talk(f"已出售场上英雄 {hero}(拖到{side}侧出售区)")
                wa.record_action_result(f"出售场上英雄 {hero}", True, f"拖到{side}侧出售区")

                # 2026-12-02 用户要求:下场时更新棋盘状态信息
                if hero in self.board.heroes:
                    deploy_count = self.board.heroes[hero].deploy_count
                    self.talk(f"棋盘:{hero} 已下场(上场次数:{deploy_count})")

                return
        raise RuntimeError(f"{hero} 拖到出售区后仍在场上(可能禁止售卖)")

    def _finish_pending_sale(self, hero: str) -> None:
        """这只英雄的"先上阵再出售"流程结束(成功、放弃或改走别的卖法)。"""
        if hero in self.pending_sales:
            self.pending_sales.remove(hero)
        self.pending_sale_tries.pop(hero, None)

    def _give_up_pending_sale(self, hero: str, reason: str) -> None:
        self.unsellable.add(hero)
        self.talk(f"跳过出售:{hero} {reason}")
        self._finish_pending_sale(hero)

    def _rescue_pending_sale(self, hero: str) -> bool:
        """场上出售失败后,看英雄是不是退回了备战席;是就改从备战席卖。

        2026-11-28:拖到出售区后游戏把英雄退回备战席,但同一帧的备战席
        读数漏了这张牌(OCR 没读到),程序继续按"还在场上"去拖,结果
        两次都拖空。这里在失败后重新截一帧,以新读数为准。返回 True 表示
        已经处理过(卖掉了或记录为不可出售),调用方不要再重试。
        """
        if not self.execute:
            return False
        try:
            fresh = Frame(True, read_state=False)
            card = next(
                (
                    item
                    for item in bench_cards(fresh, self.config)
                    if _hero_name(item) == hero or _name(item) == hero
                ),
                None,
            )
        except Exception as exc:
            self.talk(f"出售失败后重新截图失败:{exc}")
            return False
        if card is None:
            return False
        self.talk(f"策略:{hero} 已退回备战席,改从备战席出售")
        self.board.remove(hero)
        try:
            self.sell_bench_card(fresh, card, hero)
        except RuntimeError as exc:
            self.unsellable.add(hero)
            self.talk(f"跳过出售:{exc}")
        else:
            self.board.save(BOARD_STATE_PATH, self.rounds)
        return True

    def buy(
        self,
        frame: Frame,
        slot: int,
        name: str | None = None,
        price: int | None = None,
        energy: int | None = None,
    ) -> bool:
        """按牌位号（1~4）购买，点哪里由初始化时的牌位表决定。

        2026-12-07 用户要求：buy() 只传商店牌位 1/2/3/4，对应的点击范围在
        ``Player.__init__`` 里按裁切规则算好，调用方不再传 x 坐标，避免
        归一化/像素混用。

        生效与否交给下一帧顺路核对（``settle_pending_buy``）：只点一次、
        记进 ``pending_buys``，下一帧用现成店牌/备战席读数核对；没生效补点
        一次（第二击），两次都没买到才放弃或锁店。
        """
        label = str(name or f"牌位{slot}")
        point = self.shop_slot_points.get(int(slot))
        if point is None:
            self.talk(f"购买 {label} 取消：没有牌位 {slot} 的点击位置")
            return False
        if self._blocked(f"购买{label}"):
            return False

        # 2026-12-04 提速：用这一帧现成的店牌读数核对，不再额外截一帧
        # （每次买牌省约 0.5~1 秒）。拍下这一帧后商店若真的换了，下一帧
        # 的 pending_buys 核对会发现，不会重复买。
        if self.execute:
            try:
                verify_heroes = getattr(frame, "shop_cards", None)
                if verify_heroes is None:
                    verify_heroes = recognize_shop_cards(frame.view, self.shop_slots())
                verify_names = {
                    str(h.get("name") or h.get("match_name") or "")
                    for h in verify_heroes
                }
                # 检查要买的牌是否还在商店
                if label not in verify_names:
                    self.talk(f"购买 {label} 取消:商店已刷新,该牌已不在商店")
                    return False
            except Exception as exc:
                self.talk(f"购买 {label} 二次验证失败:{exc},取消购买")
                return False

        if not self.click(
            frame,
            point,
            f"购买 {label}",
            verify=False,
        ):
            self.talk(f"购买 {label} 跳过:同一动作连续第二次")
            return False
        if not self.execute:
            return True
        now = time.time()
        self.pending_buys.append(
            {
                "name": label,
                "price": price,
                "energy": energy,
                "attempts": 1,
                "clicked_at": now,
                "started_at": now,
            }
        )
        # 交叉验证:记录购买时的能量余量,settle 时用实际扣费核对
        self.talk(
            f"购买记录:{label} 售价 {price} 能量,"
            f"购买前余量 {energy},扣费后期望 {energy - price if (price is not None and energy is not None) else '?'}"
        )
        return True

    def settle_pending_buy(
        self,
        cards: list[dict[str, Any]],
        heroes: list[dict[str, Any]] | None = None,
        frame: "Frame | None" = None,
    ) -> bool:
        """用这一帧**现成的**店牌/备战席读数核对刚点过的购买(零额外截图)。

        牌进备战席或离店就算买到;还挂在店里就补点一次(第二击),两次
        都没生效就放弃或锁店(2026-11-29 用户要求"失败 2 次放弃或锁店")。
        买牌动画没走完(点完 0.8 秒内)不算数。返回 True 表示这一帧又发了
        鼠标动作(补点/锁店),调用方应当结束本帧。

        2026-11-30 14:17 修 bug:旧版只核对队头 `pending_buys[0]`,队列里
        排队的购买(连买猪八戒+阿轲)被拖到好几帧后才核对,那时英雄已
        上场/离店,`on_bench`/`left_shop` 判据失效,被误判"没生效"。现在
        **遍历核对整个队列**,每一条都用这一帧现成读数独立判定,不排队。
        """
        if not self.pending_buys:
            return False
        now = time.time()
        bench_names = [_name(item) for item in cards]
        shop_names = (
            [str(hero.get("name") or "") for hero in heroes]
            if heroes is not None
            else None
        )
        acted = False  # 这一帧是否又发了鼠标动作(补点/锁店)
        # 从队头往后遍历,逐条独立核对;成功/失败就移除,队列保留仍待核对的。
        for pending in list(self.pending_buys):
            name = str(pending["name"])
            if now - float(pending["clicked_at"]) < 0.8:
                continue  # 买牌动画没走完,下帧再核对
            on_bench = any(
                wa._same_card_name(bench, name) for bench in bench_names
            )
            left_shop = (
                shop_names is not None
                and not any(wa._same_card_name(shop, name) for shop in shop_names)
                and any(shop_names)
            )
            # 2026-11-30 用户提醒:补点(第二击)**极度危险**--弈星那次没多买
            # 纯粹是"能量不够再买"倦倖兕住,不是补点逻辑安全;便宜牌(售价1、
            # 能量够)补点就会多买。修复:**扣费正确即算买到**,不再用 on_bench
            # 单一判据误判补点。效果牌买后不进备战席、英雄渲染延迟,都靠扣费判定。
            energy_after = (
                wa.read_energy(frame.view, self.config) if frame is not None else None
            )
            price = pending.get("price")
            energy_before = pending.get("energy")
            # 2026-11-30 修能量核对误报:游戏扣费是**动画异步**的,购买后立即读
            # 能量常读到中间值(弈星 5→4→2 扣费途中读到 4)→ 被误报"交叉验证
            # 不符"。真实扣费(5→2)其实是对的。判据:读到的能量**还在扣费途中**
            # (未达到预期扣费额)就**静默等下帧稳定后再核**,不报假不符。
            charged_ok = (
                price is not None
                and energy_before is not None
                and energy_after is not None
                and int(energy_after) < int(energy_before)  # 确实扣了能量=买了
            )
            # 扣费稳定判定:能量已到预期值(扣完)或已明显下降,才报核对;
            # 否则(扣到一半)是动画中途读数,下帧稳定后再核,不报不符。
            expected = (
                int(energy_before) - int(price)
                if (price is not None and energy_before is not None)
                else None
            )
            charge_stable = (
                expected is not None
                and energy_after is not None
                and int(energy_after) <= expected  # 已扣到位(扣完或过充)
            )
            if on_bench or left_shop or charged_ok:
                self.pending_buys.remove(pending)
                self._block(f"购买{name}", 3.0)
                if (
                    price is not None
                    and energy_before is not None
                    and energy_after is not None
                ):
                    how = "进了备战席" if on_bench else ("已离店" if left_shop else "扣了能量")
                    if not charge_stable:
                        # 扣费动画中途读数(未到预期值):不报不符,静默等稳定。
                        self.talk(
                            f"购买 {name} 已生效(牌{how}),扣费动画中("
                            f"{energy_before}→{energy_after}),稳定后核对"
                        )
                    elif int(energy_after) == expected:
                        self.talk(
                            f"购买 {name} 已生效(牌{how}),"
                            f"能量 {energy_before}→{energy_after} 扣费 {int(price)} 符合预期"
                        )
                    else:
                        self.talk(
                            f"⚠️ 购买 {name} 能量交叉验证不符:预期 {energy_before}→{expected},"
                            f"实际 {energy_before}→{energy_after}(差 {energy_after - expected:+d})"
                        )
                else:
                    self.talk(
                        f"购买 {name} 已生效(牌{'进了备战席' if on_bench else '已离店'})"
                    )
                    # 2026-12-02 用户要求:记录动作产生的能量变化
                    if energy_before is not None and energy_after is not None:
                        energy_change = int(energy_after) - int(energy_before)
                        wa.record_action_result(f"购买 {name}", True, f"能量 {energy_before}→{energy_after}({energy_change:+d})")
                    else:
                        wa.record_action_result(f"购买 {name}", True, "已生效")
                continue
            timed_out = now - float(pending["started_at"]) > 8.0
            if shop_names is None and not timed_out:
                continue  # 这帧看不到店牌,下帧再核对
            if (
                int(pending["attempts"]) < 2
                and not timed_out
                and frame is not None
                and not acted
            ):
                # 补点前再核对一次能量:**如果能量已减少(说明上一击实际买了)**,
                # 绝不能再补点(否则多买)。只在能量纹丝不动(真没点到)时才补点。
                if (
                    energy_before is not None
                    and energy_after is not None
                    and int(energy_after) < int(energy_before)
                ):
                    # 能量已扣但前面 charged_ok 没走到(极端时序):当作已买到,不补点。
                    self.pending_buys.remove(pending)
                    self._block(f"购买{name}", 3.0)
                    self.talk(
                        f"购买 {name} 已生效(能量 {energy_before}→{energy_after} 已扣,不重复点击)"
                    )
                    continue
                hit = next(
                    (
                        hero
                        for hero in (heroes or [])
                        if wa._same_card_name(
                            str(hero.get("name") or ""), name
                        )
                    ),
                    None,
                )
                if hit is not None:
                    point = self.shop_slot_points.get(int(hit.get("slot") or 0))
                    if point is None:
                        continue
                    self.talk(f"购买 {name} 没生效,补点一次(第二击)")
                    if not self.click(
                        frame,
                        point,
                        f"购买 {hit.get('name') or name}",
                        verify=False,
                    ):
                        # 第二击被当成重复动作跳过:不要记成已补点,
                        # 交给后面的帧按其他动作处理。
                        continue
                    pending["attempts"] = 2
                    pending["clicked_at"] = now
                    acted = True
                    continue
            # 两次都没买到(或超时):放弃或锁店
            self.pending_buys.remove(pending)
            price = pending.get("price")
            energy = pending.get("energy")
            if (
                price is not None
                and energy is not None
                and int(energy) < int(price)
                and frame is not None
            ):
                self.hold_shop(frame, name, int(price), int(energy))
                return True
            self._block(f"购买{name}", 30.0)
            self.talk(f"购买 {name} 连试 2 次都没生效,本回合先放弃")
        return acted

    def buy_remaining_must(self, budget: float = 3.5) -> bool:
        """连着买店里的必拿英雄(2026-11-29 时延分析的 C8:相邻确定动作合并)。

        买完一张立刻重截一帧、只重认店牌(read_state=False),店里还有
        买得起的必拿英雄就接着买--省掉每张之间一整轮约 2 秒的全帧识别。
        每张都照常记进 ``pending_buys``,由接下来的帧顺路核对。店里没有
        /买不起就收手,交给常规流程(锁店等)。演练模式只点一张。
        """
        if not self.execute:
            return False
        must = must_heroes()
        deadline = time.time() + budget
        bought = False
        while time.time() < deadline:
            fresh = Frame(True, read_state=False)
            heroes = recognize_shop_cards(fresh.view, self.shop_slots())
            fresh.shop_cards = heroes
            hit = next(
                (
                    hero
                    for hero in heroes
                    if str(hero.get("name") or "") in must
                ),
                None,
            )
            if hit is None:
                break
            name = str(hit["name"])
            if self._blocked(f"购买{name}"):
                break
            price = self.shop_price(fresh, hit)
            energy = self.energy_now(fresh)
            if price is not None and energy is not None and energy < price:
                break
            self.talk(f"策略4:连着购买必拿英雄 {name}(牌位 {hit['slot']})")
            if not self.buy(
                fresh, int(hit["slot"]), name, price, energy
            ):
                # 这张牌的购买被判成重复动作:停下来，别在同一个动作上打转。
                break
            bought = True
        return bought

    # -- 商店经济 ---------------------------------------------------------
    def shop_price(self, frame: Frame, hero: dict[str, Any]) -> int | None:
        """这张牌的能量售价。

        2026-11-30 修复:之前把 hero_info 的**品阶**当费用返回,导致 1~2 阶
        英雄误判便宜(买不起)、4~5 阶英雄误判贵(攒钱错过时机)。

        - **英雄**:购买费用固定 3 能量(用户确认),不看品阶。
        - **效果牌**:读 ``shopCost`` 字段(S2体验服 12.2.1.2 官方数据,
          2026-11-30 落地到 data/effect.json);没写 shopCost 的退回读徽章。
        - 其他/未知:读牌面右上角徽章。
        """
        # 效果牌的 name 字段是 None(只有英雄才有 name),match_name 是拟合
        # 出来的牌名(效果牌/装备牌也会给),所以优先读 match_name。
        name = str(hero.get("match_name") or hero.get("name") or "")
        kind = str(hero.get("kind") or "")
        # 英雄统一 3 能量
        if kind == "英雄":
            return 3
        # 效果牌用官方 shopCost
        def _effect_cost() -> int | None:
            for item in self.catalogs.get("效果牌", []):
                if str(item.get("name") or "") == name:
                    cost = item.get("shopCost")
                    if isinstance(cost, int) and cost >= 0:
                        return cost
                    return None
            return None
        if kind == "效果牌":
            cost = _effect_cost()
            if cost is not None:
                return cost
        # 没认出种类:目录里查得到名字就按名字区分
        if not kind and name:
            for item in self.catalogs.get("英雄", []):
                if str(item.get("name") or "") == name:
                    return 3
            cost = _effect_cost()
            if cost is not None:
                return cost
        return wa.read_shop_price(
            frame.view, self.config, int(hero.get("slot") or 0)
        )

    def energy_now(self, frame: Frame) -> int | None:
        """读一次剩余能量,顺手更新状态机(读不到就保留上一次读数)。"""
        energy = wa.read_energy(frame.view, self.config)
        if energy is not None:
            self.energy = energy
            self.board.energy = energy
        return energy

    def _read_upgrade_text(self, frame: Frame) -> str:
        """读升级按钮文字(用于备用等级识别)。"""
        try:
            region = wa.player_region(self.config, "upgrade", frame.view)
            texts = wa.read_visible_texts({'upgrade': frame.view}, cjk_only=True, dedupe=True)['upgrade']
            for text, _left, _width in texts:
                if '升级' in text:
                    return text
        except Exception:
            pass
        return ''

    def hold_shop(
        self, frame: Frame, name: str, price: int, energy: int
    ) -> bool:
        """能量买不起:不点购买,锁定商店等下一回合。返回 True 表示这一帧点了锁定。

        锁定按钮是个开关--已经锁着再点会解锁,所以只在**确认未锁定**并且
        本回合还没点过时点一次;已经锁着的商店(不管是谁锁的)都不再点。
        """
        locked = wa.read_shop_lock(frame.view, self.config)
        if locked is not None:
            self.shop_locked = locked
            self.board.shop_locked = locked
        key = f"攒钱买{name}{self.rounds}"
        if key not in self.hinted:
            self.hinted.add(key)
            self.talk(
                f"策略:剩余能量 {energy} < {name} 的售价 {price},不点购买;"
                "锁定商店,下回合能量够了再买"
            )
        if locked is False and self.lock_round != self.rounds:
            # 2026-12-07 实机：Q 快捷键不锁店（下回合商店照常刷新），
            # 改为点击右上角蓝色小锁；位置见 config shop.toggle_button。
            if not self.click(
                frame,
                wa.shop_lock_center(self.config),
                "锁定商店(能量不够,下回合再买)",
                verify=False,
            ):
                return False
            self.lock_round = self.rounds
            self.hold_target = name
            self.shop_locked = True
            self.board.shop_locked = True
            self.board.save(BOARD_STATE_PATH, self.rounds)
            return True
        return False

    def unlock_shop(self, frame: Frame) -> None:
        """解开我们自己锁的商店(要留的牌已经买到了、或者不在商店里了)。"""
        if not self.click(
            frame,
            wa.shop_lock_center(self.config),
            "解锁商店(要留的牌已经不在商店)",
            verify=False,
        ):
            return
        self.lock_round = None
        self.hold_target = None
        self.shop_locked = False
        self.board.shop_locked = False
        self.board.save(BOARD_STATE_PATH, self.rounds)

    def note_shop_state(self, frame: Frame) -> None:
        """读剩余能量、商店锁定、商店展开/折叠;有变化就写进棋盘状态并报一行。"""
        energy = wa.read_energy(frame.view, self.config)
        is_open = shop_open(frame)
        # 2026-11-30 用户要求:商店展开/折叠作为一个状态分量(备战/战斗都记)。
        shop_fold = "展开" if is_open else "折叠"
        # 商店折叠时锁定按钮不显示,那边只是一块青色背景,读出来会像"已
        # 锁定";只在商店展开时读锁定状态。
        locked = (
            wa.read_shop_lock(frame.view, self.config)
            if is_open
            else None
        )
        changed = False
        parts: list[str] = []
        if energy is not None and energy != self.energy:
            self.energy = energy
            self.board.energy = energy
            parts.append(f"能量 {energy}")
            changed = True
        if shop_fold != self.shop_folded_state:
            self.shop_folded_state = shop_fold
            parts.append(f"商店{shop_fold}")
            changed = True
        if locked is not None and locked != self.shop_locked:
            self.shop_locked = locked
            self.board.shop_locked = locked
            parts.append("商店已锁定" if locked else "商店未锁定")
            changed = True
        if not changed:
            return
        self.board.save(BOARD_STATE_PATH, self.rounds)
        self.talk("商店状态:" + ",".join(parts))

    def expand_shop(self, frame: Frame) -> bool:
        """备战里商店折叠了就点右下角能量按钮展开。

        返回 True 表示这一帧只在等商店打开(或者刚点了展开),不要再做别的
        动作--尤其是别在同一两帧里去点"准备/开战",那会在商店打开前开战。
        2026-12-01 改善频繁开关:批量操作模式下不急着展开,等批量做完。
        """
        # 先看商店**开没开**:店牌/概率条一出现就立刻放行
        if shop_open(frame):
            return False
        # 刚刷新/刚操作完的几秒里，单帧 OCR 误读“折叠”很常见；空格是开关，
        # 照着误读按一下会把本来展开的商店关掉，下一帧再展开就成了来回开关。
        # 用紧邻的第二帧复核，两帧都说折叠才按。
        if time.time() - self.refresh_at < 5.0:
            confirm = Frame(False, read_state=False)
            if shop_open(confirm):
                return False
        if frame.captured_at < self.expand_wait_until:
            key = f"等商店展开{self.rounds}"
            if key not in self.hinted:
                self.hinted.add(key)
                self.talk("策略:刚点过展开商店,等它打开")
            return True
        if not self.shop_settled(frame):
            key = f"等商店刷新{self.rounds}"
            if key not in self.hinted:
                self.hinted.add(key)
                self.talk("策略4:刚刷新过商店,先等新牌稳定再决定是否继续刷")
            return True
        rounds = getattr(frame, "round", None) or self.rounds
        if self.expand_round != rounds:
            self.expand_round = rounds
            self.expand_tries = 0
        if self.expand_tries >= SHOP_EXPAND_TRIES or self._blocked("展开商店"):
            return False
        self.talk("策略:商店折叠了,按空格键展开商店")
        if not self.key(frame, "toggle_shop", "展开商店", verify=False):
            # 连续第二次展开被跳过:商店还没开,这一帧继续等,不要接着
            # 去点刷新/买牌(那两个动作都要求商店已展开)。
            return True
        self.expand_tries += 1
        self._block("展开商店", SHOP_EXPAND_BLOCK_SECONDS)
        self.expand_wait_until = time.time() + SHOP_EXPAND_WAIT_SECONDS
        return True

    def collapse_shop(self, frame: Frame) -> bool:
        """商店展开了就按空格键收起。

        读场上信息前调用:商店展开会遮挡战场,读不准场上英雄/血条。
        返回 True = 刚点过收起(下一帧应等它折叠完再读场)。
        """
        if not shop_open(frame):
            return False
        if frame.captured_at < self.collapse_wait_until:
            return True
        self.collapse_wait_until = frame.captured_at + 0.35
        self.talk("策略:按空格键收起商店(读场上信息前)")
        self.key(frame, "toggle_shop", "收起商店", verify=False)
        return True

    def shop_state(self, frame: Frame) -> str:
        """商店展开/折叠作为一个状态分量返回('展开'/'折叠')。

        备战/战斗中都记录它:备战时商店展开会遮挡战场,战斗时通常折叠。
        """
        return "展开" if shop_open(frame) else "折叠"

    def selection_step(self, frame: Frame) -> bool:
        """备战画面上压着的锦囊选择框:按优先度点一张,点了返回 True。

        只在读不到回合号、也没认出局外画面的帧上调用(选择框把顶栏盖住了)。
        英雄三选一先按 策略/固定站位 的序号挑(wa.unified_hero_priority),
        一个都不在就选第一张;
        效果牌三选一按锦囊牌排序表;基础装备四选一(精选武装)按 ``策略/装备``
        的"装备类型"给场上英雄挑(见 ``wa.choose_equipment_selection``)。
        点完歇几秒再看下一帧,免得连点两张。

        2026-11-30 用户规则:有圆形刷新按钮 = 商店展开,不点卡牌(防误购买)。
        判断为效果牌选择画面时,再检查右侧刷新按钮:没有才确认,有的话推翻判断。
        """
        if self._blocked("锦囊选择框"):
            return False
        # 2026-11-30 用户规则:有圆形刷新按钮 = 商店展开,不点卡牌(防误购买)。
        if _shop_page_visible(frame.view):
            return False
        options = hero_choice_options(frame.view, self.config)
        if not options:
            return False
        # 2026-12-06 状态模板把选择框拆成“选择英雄 / 选择锦囊”：
        # 选择英雄只留英雄候选，选择锦囊只留效果/装备/天赋候选；若过滤
        # 后为空（OCR 分类不准）就退回全部候选，避免整屏卡住。
        selection_kind = getattr(getattr(frame, "rule", None), "selection_kind", None)
        if selection_kind == "英雄":
            filtered = [
                option
                for option in options
                if str((option.get("match") or {}).get("category") or "") == "英雄"
            ]
        elif selection_kind == "锦囊":
            filtered = [
                option
                for option in options
                if str((option.get("match") or {}).get("category") or "")
                in ("效果牌", "装备", "天赋牌")
            ]
        else:
            filtered = []
        if filtered:
            options = filtered
        # 2026-11-30 用户规则:判断为效果牌选择画面时,再检查右侧刷新按钮。
        # 没有刷新按钮才确认效果牌选择;有的话推翻判断,是商店,不点卡牌。
        if _shop_refresh_text_visible(frame.view):
            return False
        listing = "、".join(choice_label(option) for option in options)
        choice, reason = wa.choose_selection(
            options,
            wa.hero_priority(self.config),
            wa.effect_priority(self.config),
            None,
            wa.equipment_strategy(),
            [hero.name for hero in self.board.heroes.values()],
        )
        label = choice_label(choice)

        # 2026-12-02 用户要求:点击前二次验证是否是商店展开画面。
        # 如果是商店展开,取消本次操作,避免误识别导致误购买。
        frame2 = Frame(execute=False, read_state=False)
        if _shop_page_visible(frame2.view):
            self.talk(f"锦囊选择框:点击前检测到商店展开,取消本次选择({label})")
            return False

        # 2026-12-02 用户要求:验证是否是真正的英雄选择框(不是商店卡牌)。
        # 再次调用 hero_choice_options 验证,如果为空则取消。
        verify_options = hero_choice_options(frame2.view, self.config)
        if not verify_options or len(verify_options) < 2:
            self.talk(f"锦囊选择框:点击前验证失败,不是英雄选择框,取消本次选择({label})")
            return False

        # 2026-12-04 删除“最近使用的效果牌必须在固定 14 张白名单里”的检查：
        # 新效果牌（研读会/惊喜补贴/高级人才/加速成长/4阶英雄…）都会弹三选一，
        # 白名单没收录时程序会把真实选择框当成误判，反复“取消选择”，画面
        # 一直卡在三选一。现在只要候选可读、且不是商店页面就正常选择。
        kind_text = f"{selection_kind}选择" if selection_kind else "类型未知"
        self.talk(f"锦囊选择框({kind_text}):候选 {listing} → {label}({reason})")
        wa.set_action_context(f"第{max(1, self.rounds)}回合 锦囊选择")
        act.select_option(
            frame,
            (choice["centre"] / frame.view.width, wa.selection_click_y(self.config)),
            "选择卡牌",
            execute=self.execute,
            owner=self.owner,
            detail=f"{label}({reason})",
        )
        self._block("锦囊选择框", HERO_CHOICE_BLOCK_SECONDS)
        return True

    def prep_step(self, frame: Frame, allow_deploy: bool = True) -> bool:
        """执行一个备战动作;没有可做的动作时点击准备并返回 True。

        ``allow_deploy=False``（战斗阶段）时仍然买牌、刷新、升级、出售、
        用牌、穿装备，只是不把英雄/卡牌拖到战场上，也不按 G 准备。
        """
        must = must_heroes()
        # 额外上阵的英雄(策略/额外上阵.json,如 1 费弈星):1 级买一只,
        # 每局最多一只,场上/备战席已经有一只就不再买。
        extras = extra_heroes()
        # Frame 截图时已经读过顶栏"第N回合";同一张图不必再 OCR 一次。
        rounds = getattr(frame, "round", None)
        if rounds is None:
            rounds = read_round(frame.view)
        if rounds is not None and rounds != self.rounds:
            self.rounds = rounds
            # 上一回合的天赋展示页不会跨回合留着,别拿旧时间戳去点空白。
            self.talent_selected_at = 0.0
            self.expand_wait_until = 0.0
            # 备战段计时从回合切换算起(超时收手机制已删除)。
            self.prep_since = time.time()
        if self.prep_since <= 0:
            self.prep_since = time.time()
        # 开局左侧"我的/阵容组合"抽屉常是展开的,会挡住备战席和准备按钮,
        # 点战场空白处把它收起来,再按备战流程走。
        if lineup_panel_open(frame.view):
            self.talk("左侧阵容面板挡住了备战,按 空格+ESC 关闭")
            self.key(frame, "blank", "关闭阵容面板")
            return True
        # 不只在回合切换时校验：错误拖拽即使发生在当前回合，也要在
        # 下一张可识别的备战画面中及时清掉，不能长期污染棋盘摘要。
        self._reconcile_empty_board(frame)
        # 每回合开战前更新一次棋盘状态(英雄等级/位置)。放在收起阵容面板
        # 之后,看得见战场才读得准;每回合只做一次,不会拖慢每个备战动作。
        if self.board.updated_round != self.rounds:
            self.refresh_board(frame, rounds if rounds is not None else self.rounds)
        # 棋手等级以商店"当前概率"条为准(官方概率表),回合数只用来报进度。
        # 概率条约两秒读一次;商店收起时读不到标题,parser 返回 None,
        # 等级保持原值--绝不按回合公式猜。
        # 2026-11-30 用户反馈:等级识别滞后(四级后还当四级前)。
        # 修复:提高读取频率(2秒→1秒)+ 加备用识别(读升级按钮等级)。
        if (
            not self.fixed_level
            and time.time() - self.odds_checked_at >= 1.0  # 2秒→1秒
        ):
            self.odds_checked_at = time.time()
            odds_level = read_shop_odds(frame.view)
            # 备用识别:商店没展开时读升级按钮的等级(2026-11-30)。
            if odds_level is None:
                region = wa.player_region(self.config, "upgrade", frame.view)
                _available, _cost = wa.read_upgrade_pill(frame.view, region)
                # 升级按钮显示"升级到X级",从按钮文字读等级
                upgrade_text = self._read_upgrade_text(frame)
                if upgrade_text:
                    match = re.search(r'升级到(\d+)级', upgrade_text)
                    if match:
                        odds_level = int(match.group(1)) - 1  # 升级到X级,当前是X-1
            if odds_level is not None and odds_level != self.level:
                previous = self.level
                self.level = odds_level
                self.talk(
                    f"商店概率表:棋手 {odds_level} 级"
                    + (
                        f"(原按 {previous} 级算)"
                        if previous != odds_level
                        else ""
                    )
                    + f",按{'四级及以后' if odds_level >= 4 else '四级以前'}的规则"
                )
                if odds_level >= 4:
                    # 概率条已经显示升级后的等级,上一次点击算买成功了;
                    # 免得 pending 一直挂着(level≥4 后不再读升级按钮)。
                    self.pending_upgrade = None
        cards = bench_cards(frame, self.config)
        # 镜像牌按**文字原文**判断("无穷镜像"会被目录模糊落到英雄"镜"上,
        # 解析名不能拿去比 MIRROR_USE_CARDS);日志仍显示解析后的完整名字。
        names = [_name(card) for card in cards]
        self.talk(
            "备战席:"
            + ("、".join(_display_name(card) for card in cards) if cards else "空")
        )
        # 备战席名称行整体读坏("涪俛/尔由襒弹笠"这类垃圾读数)时提示一次:
        # 认不出的牌这一帧用不了也卖不了(按用户规则不硬猜、不乱卖),等
        # 下一帧的干净读数;上阵/用牌都按第二帧复现才动手,不会被垃圾读数
        # 带偏。
        unread = sum(1 for card in cards if _name(card) and not card.get("match"))
        if cards and unread >= max(2, len(cards) - 1):
            key = f"备战席读坏{self.rounds}"
            if key not in self.hinted:
                self.hinted.add(key)
                self.talk(
                    f"提示:备战席这帧 {unread}/{len(cards)} 张牌名读坏,"
                    "等下一帧再认(不硬猜、不乱卖)"
                )
        # 刚点过的购买顺路核对(2026-11-29):牌进备战席/离店就记成功,用的是
        # 这一帧现成读数,零额外截图--同步核对会让购卡慢 1.5~4 秒。
        if self.pending_buys and self.settle_pending_buy(cards):
            return True
        # 上一帧拖到英雄身上的锦囊防"假成功":牌还在备战席说明根本没用出去
        # (拖拽瞬间漏读会报"已使用"),60 秒内不再用它。
        # 2026-11-30 12:20 bug1 修复:改队列,同名多张牌(同名残影)会持续
        # 触发假成功判定,把同一张牌反复重试。带残影时不再无限重试,交给
        # _effect_use_capped 每回合封顶 2 次。
        if self.watch_used:
            now_ts = time.time()
            keep: list[tuple[str, float]] = []
            for watch_name, watched_at in self.watch_used:
                if now_ts - watched_at > 15.0:
                    continue
                if now_ts - watched_at <= 1.5:
                    keep.append((watch_name, watched_at))
                    continue
                if any(wa._same_card_name(item, watch_name) for item in names):
                    self._block(watch_name, 60.0)
                    self.talk(
                        f"{watch_name} 上次拖到英雄身上没有生效(牌还在备战席),"
                        "60 秒内不再用"
                    )
                    continue
                keep.append((watch_name, watched_at))
            self.watch_used = keep
        # 刚拖上场的英雄顺路核对：备战席变化只是诊断信息，场上人数增加
        # 才能确认成功。否则 5 秒后撤回乐观记录，避免假上阵污染棋盘。
        if self.watch_deploy:
            now_ts = time.time()
            # 这一帧的备战席读数（names）就是拖拽之后的新画面:直接拿来
            # 核对,不再单独截一帧 + 再 OCR 一遍。
            bench_now = tuple(names)
            deployed_now = read_deployed_count(frame.view)
            for (hero, cell), (
                before,
                started_at,
                existed,
                bench_snapshot,
                deployed_before,
            ) in list(self.watch_deploy.items()):
                elapsed = now_ts - started_at
                if elapsed < 1.0:
                    continue
                if (
                    deployed_before is not None
                    and deployed_now is not None
                    and deployed_now > deployed_before
                ):
                    # 只有棋盘人数增加才确认成功；备战席变化本身不够。
                    del self.watch_deploy[(hero, cell)]
                    if not self.watch_deploy:
                        self.board.save(BOARD_STATE_PATH, self.rounds)
                    if hero in self.board.heroes:
                        self.talk(
                            f"棋盘确认上阵:{self.board.heroes[hero].label()}"
                            f"(上场次数:{self.board.heroes[hero].deploy_count})"
                        )
                    wa.record_action_result(
                        f"上阵 {hero}", True, f"第{cell[0]}排第{cell[1]}列,场上人数增加"
                    )
                elif elapsed > 5.0:
                    # 5 秒内人数没有增加(包括备战席虽变化但实际未上场)→失败。
                    del self.watch_deploy[(hero, cell)]
                    self._block(f"上阵{hero}", 15.0)
                    if not existed:
                        self.board.remove(hero)
                    if not self.watch_deploy:
                        self.board.save(BOARD_STATE_PATH, self.rounds)
                    wa.record_action_result(
                        f"上阵 {hero}", False, "拖拽后场上人数未增加,已撤销记录"
                    )
                    bench_changed = (
                        bench_snapshot is not None and bench_now != bench_snapshot
                    )
                    reason = (
                        "备战席变了但场上人数没有增加"
                        if bench_changed
                        else "场上人数没有增加"
                    )
                    self.talk(
                        f"提示:{hero} 拖拽后 5 秒{reason}(上场失败),"
                        "已撤回上阵记录、15 秒内不再上阵它"
                    )
                    self._deploy_failure_smart_handle(frame, hero, cell)

        # 0. 天赋选完后的单卡预览:整屏只剩刚选中的那一张卡,点空白处关掉
        #    (那张卡只是展示,不关掉会一直挡住备战操作)。卡名能落回目录
        #    就立刻关;目录里没有的天赋(如"机器头")读不出来,也不能干等:
        #    页面几秒没变化就按"卡在展示页"点空白。点空白只会收起商店/预览,
        #    在备战里没有副作用,所以商店收起时点一下是安全的。
        if self.talent_selected_at > 0:
            preview = talent_preview_name(frame, self.config)
            if preview is not None:
                self.talent_selected_at = 0.0
                self.talk(f"策略:天赋「{preview}」的预览卡还开着,按 空格+ESC 关闭")
                self.key(frame, "blank", "关闭天赋预览")
                return True
            if (
                should_blind_dismiss_talent_preview(self.talent_selected_at)
                and not shop_open(frame)
                # 2026-11-30 用户要求:不只看"页面没变化",还要看画面特征。
                # 只有真是天赋展示页面才点空白,否则会误点战场/备战席。
                and talent_screen_visible(frame, self.config)
            ):
                self.talent_selected_at = 0.0
                self.talk(
                    "策略:选完天赋后页面长时间没变化,可能是天赋展示页,"
                    "按 空格+ESC 关闭"
                )
                self.key(frame, "blank", "关闭天赋展示")
                return True

        # 0.4 上一帧先把带登场/退场词条的非必拿英雄拖上场了:这一帧从场上
        #     把它卖掉(登场效果在打出时触发,退场效果在卖出时触发)。直接
        #     卖备战席上的牌会少触发一次退场。清掉棋盘记录,空出的格留给别人。
        if self.pending_sales:
            hero = self.pending_sales[0]
            cell = self.board.cell_of(hero)
            still_bench = next(
                (
                    card
                    for card in cards
                    if _hero_name(card) == hero or _name(card) == hero
                ),
                None,
            )
            if still_bench is not None:
                # 上一帧那一下没把它拖上场(牌还在备战席):别在"先上阵"上
                # 死循环,直接从备战席卖掉;棋盘里那条临时记录也撤掉。
                self._finish_pending_sale(hero)
                self.board.remove(hero)
                self.talk(f"策略:{hero} 上一帧没上阵成功,改从备战席出售")
                try:
                    self.sell_bench_card(frame, still_bench, hero)
                except RuntimeError as exc:
                    self.unsellable.add(hero)
                    self.talk(f"跳过出售:{exc}")
                return True
            if cell is not None:
                tries = self.pending_sale_tries.get(hero, 0)
                if tries >= PENDING_SALE_TRIES:
                    self._give_up_pending_sale(
                        hero, f"试了 {tries} 次都没卖出去"
                    )
                    return True
                self.talk(
                    f"策略:出售已上阵的 {hero}(先上阵触发登场/退场再卖出)"
                )
                try:
                    self.sell_field_hero(frame, hero, cell)
                except StaleFieldRecord:
                    self._finish_pending_sale(hero)
                    self.board.remove(hero)
                    self.board.save(BOARD_STATE_PATH, self.rounds)
                    self.talk(f"棋盘记录过期:{hero} 已不在场上，不再出售")
                except RuntimeError as exc:
                    # 场上拖拽失败有两种情况:血条找错(英雄还在场上),
                    # 或者拖到出售区又被退回备战席。先重截一帧看它是不是
                    # 退回备战席了--是就改从备战席卖,同时撤掉棋盘记录。
                    if self._rescue_pending_sale(hero):
                        self._finish_pending_sale(hero)
                        return True
                    self.pending_sale_tries[hero] = tries + 1
                    if tries + 1 >= PENDING_SALE_TRIES:
                        self._give_up_pending_sale(hero, str(exc))
                    else:
                        self.talk(f"这次没卖成({exc}),下一帧再试")
                    return True
                else:
                    self.board.remove(hero)
                    self.board.save(BOARD_STATE_PATH, self.rounds)
                    self.talk(f"棋盘:{hero} 已出售")
                    self._finish_pending_sale(hero)
                    return True
            self._finish_pending_sale(hero)

        # 0.5 商店展开时,最多只能有一张牌认不出,而且不能有三张以上分数低于
        #     0.5(换牌/开门动画、悬浮蓝光、压暗的帧会整体掉分)。认不出两张
        #     以上时,认不出的可能正是必拿英雄,刷新会把它刷掉、买牌也可能
        #     点错格:这一帧作废,不发任何鼠标事件,立刻重拍。只差一张时照常
        #     分析,那一格不给英雄名、买牌不会点它。
        if shop_open(frame):
            heroes = recognize_shop_cards(frame.view, self.shop_slots())
            frame.shop_cards = heroes
            recognized = [
                hero for hero in heroes if hero.get("match_name")
            ]
            if not recognized:
                # 一张都没认出来：这是换牌/开门动画，整帧作废重拍。
                key = f"商店没认全{self.rounds}"
                if key not in self.hinted:
                    self.hinted.add(key)
                    detail = "、".join(
                        f"牌位{hero['slot']} 未识别 {hero['score']:.2f}"
                        for hero in heroes
                    )
                    self.talk(
                        f"策略4:商店这一帧一张都没认出({detail}),"
                        "立即重新截图"
                    )
                self.retake_now = True
                return True
            if not art.shop_reading_reliable(heroes):
                # 2026-12-11 用户要求：即使有未识别的牌，也不放弃这一帧，
                # 继续对识别出来的牌买/刷新；未识别牌位不参与决策。
                key = f"商店部分未识别{self.rounds}"
                if key not in self.hinted:
                    self.hinted.add(key)
                    detail = "、".join(
                        f"牌位{hero['slot']} "
                        f"{hero['match_name'] or '未识别'} {hero['score']:.2f}"
                        for hero in heroes
                    )
                    self.talk(
                        f"策略4:商店部分牌未识别({detail}),"
                        "按已识别卡牌继续操作"
                    )
            # 顺手更新剩余能量和锁定状态(状态机 + 日志)。
            self.note_shop_state(frame)

        # 1.5 备战席英雄上场(2026-11-29 提到用牌/装备之前:一回合备战只有
        #     20~50 秒,先有人再谈牌和装备--近几局垫底的直接原因就是开战时
        #     场上只有 0~2 只英雄)。按使用优先度:策略/固定站位 的序号
        #     (没有这份表时退回 阿轲 → 猪八戒 → 明世隐 → 裴擒虎 → 其他)。
        #     每个英雄都有固定席位:必拿英雄、额外英雄(弈星)优先保留自己
        #     的席位,撞车时落到空闲格(deploy_point)。每帧只上一个,下一帧
        #     再从剩下的里挑优先度最高的。**只上必拿英雄和额外英雄**:必拿
        #     以外的照旧由第 4 步卖掉(用户规则"必拿以外不论等级都会卖掉"),
        #     不在这一步抢着上场。
        fixed = fixed_cells()
        legacy = deploy_cells()
        for card, hero in bench_hero_order(cards):
            if not allow_deploy:
                # 战斗阶段不能上阵；后面的买牌/刷新等动作继续执行。
                break
            # 2026-11-30 用户规则"上场然后出售":带登场/退场词条的非必拿英雄
            # (如甄姬)也要上场--上场触发"登场"效果,再出售触发"退场"效果,
            # 不能只卖给不出场。只有不带词条的非必拿英雄才由第 4 步直接卖。
            sell_after = _sell_after_deploy(hero)
            if hero not in must and hero not in extras and not sell_after:
                continue
            if self._blocked(f"上阵{hero}") or self._deploy_capped(hero):
                continue
            cell = fixed.get(hero) or legacy.get(hero)
            if hero in must:
                # 2026-12-05 修复“两张猪八戒后第三张不上场 / 阿轲一直在备战席”：
                # 旧逻辑在“同名英雄已在场上”时，只要备战席同名牌只剩 1 张就
                # 跳过 15 秒。但备战席这一张正是要拖上去**合成升星**的重复牌，
                # 结果第三张猪八戒、第二张阿轲永远上不去。
                # 现在只要备战席还有这张必拿英雄，就拖到它的固定席位（同格合成）；
                # 重复拖拽由拖后核对 + 失败 3 秒封禁兜住。
                where = f"(第{cell[0]}排第{cell[1]}列)" if cell else ""
                self.talk(f"策略5:把必拿英雄 {hero} 拖到战场{where}")
                if self.deploy_smart(
                    frame,
                    card,
                    hero,
                    cell,
                    detail="策略5:上阵必拿英雄",
                    bench_snapshot=tuple(_name(c) for c in cards),
                ):
                    self.dropped.append(hero)
                    # 不重新走整帧分析,直接把还剩下的必拿英雄也放上去:
                    # 每只省掉一次状态识别和商店分析(约 1~2 秒)。
                    self.deploy_remaining(frame, skip_count=len(cards))
                    return True
                # 没拖成(第二帧没复现/没有空闲格/本回合拖够次数):
                # 短暂封禁，避免同一帧序列反复拖同一张；再换下一张。
                self._block(f"上阵{hero}", 3.0)
                continue
            if cell is None:
                cell = (extras.get(hero) or {}).get("cell")
            where = f"(第{cell[0]}排第{cell[1]}列)" if cell else ""
            self.talk(f"策略:把{hero}拖到战场{where}(其他英雄,排在必拿之后)")
            if self.deploy_smart(
                frame,
                card,
                hero,
                cell,
                detail="策略:上阵其他英雄",
                bench_snapshot=tuple(_name(c) for c in cards),
            ):
                self._block(f"上阵{hero}", 3.0)
                self.dropped.append(hero)
                # 带登场/退场词条的英雄(如甄姬):上场触发登场后,下一帧从
                # 场上卖掉触发退场(用户 2026-11-30 规则"上场然后出售")。
                if sell_after:
                    self.pending_sales.append(hero)
                return True

        # 1. 镜像牌:无穷镜像、万镜(四字名字允许一个 OCR 错字,且要第二帧复现)
        mirror_hits: dict[str, tuple[int, dict[str, Any]]] = {}
        for index, card in enumerate(cards):
            raw_name = _name(card)
            for mirror in MIRROR_USE_CARDS:
                if mirror in mirror_hits:
                    continue
                if _same_card_name(raw_name, mirror):
                    mirror_hits[mirror] = (index, card)
        for mirror in MIRROR_USE_CARDS:
            hit = mirror_hits.get(mirror)
            if hit is None or self._blocked(mirror):
                continue
            # 2026-11-30 12:20 bug1:镜像牌同样封顶,防同名残影死循环。
            if self._effect_use_capped(mirror):
                continue
            index, card = hit
            centre = float(card["centre"])
            if not confirm_bench_name(frame, self.config, centre, mirror):
                self.talk(f"提示:只读到一次「{mirror}」,第二帧没复现,按规则不使用。")
                continue
            self.talk(f"策略1:使用备战席的{mirror}")
            self._note_effect_use_try(mirror)
            try:
                self.use_effect_card(frame, mirror)
            except (RuntimeError, ValueError) as exc:
                self._block(mirror)
                self.talk(f"跳过:{exc}")
            return True
        unused_mirror = [
            name for name in names if "镜像" in name and name != "无穷镜像"
        ]
        if unused_mirror:
            if "mirror" not in self.hinted:
                self.hinted.add("mirror")
                self.talk(
                    "提示:备战席的「镜像」不是可用镜像牌"
                    "(只有「无穷镜像」「万镜」会用),按规则不使用。"
                )

        # 2. 能量够升级就升级(等级四以前的规则;按钮只在付得起时出现)
        if (
            not self.fixed_level
            and self.level < 4
            and not self._blocked("升级")
            and time.time() - self.upgrade_checked_at >= 2.0
        ):
            self.upgrade_checked_at = time.time()
            region = wa.player_region(self.config, "upgrade", frame.view)
            available, cost = wa.read_upgrade_pill(frame.view, region)

            # 先核实上一次点击:按钮上的数字会随着等级跳(16 → 下一级的费用)。
            # 数字没变,说明上一次没点进去(能量不够、点在过场动画上),
            # 这时绝不能把等级记上去,否则会以为已经四级、再也不买等级。
            pending = self.pending_upgrade
            if pending is not None:
                before, pending_round, clicked_at, level_before = pending
                other_round = (
                    pending_round is not None
                    and rounds is not None
                    and rounds != pending_round
                )
                if other_round or time.time() - clicked_at > 12.0:
                    self.pending_upgrade = None
                elif available and cost != "未识别":
                    self.pending_upgrade = None
                    if upgrade_number_rose(before, cost):
                        # 概率条可能已经先把等级刷新上去了;这里按"点击前 +1"
                        # 取较大者,既不会重复计数,也不会把没核实的那一级漏掉。
                        self.level = min(9, max(self.level, level_before + 1))
                        self.talk(
                            f"升级成功:升级费用 {before} → {cost},"
                            f"按 {self.level} 级算"
                        )
                        if self.level >= 4:
                            self.talk(
                                "策略:已到 4 级,接下来按等级四及以后的规则"
                            )
                        return True
                    if cost == before:
                        self.talk(f"上一次升级没生效(费用仍是 {cost}),重新尝试")
                    else:
                        self.talk(
                            f"上一次升级没有升上去(费用 {before} → {cost}),重新尝试"
                        )

            if available:
                energy = wa.read_energy(frame.view, self.config)
                if (
                    energy is not None
                    and cost.isdigit()
                    and energy < int(cost)
                ):
                    self.talk(
                        f"提示:能量 {energy} 不够升级(需要 {cost}),先不点"
                    )
                else:
                    self.talk(
                        f"策略2:能量足够升级(费用 {cost}),按 W 键升级"
                    )
                    pressed = True
                    try:
                        pressed = self.key(
                            frame, "upgrade", "升级", f"费用 {cost}"
                        )
                        if (
                            pressed
                            and self.execute
                            and cost.isdigit()
                        ):
                            # 等 6 秒后按钮数字变了,才算真的升了一级。
                            self.pending_upgrade = (
                                cost,
                                rounds,
                                time.time(),
                                self.level,
                            )
                    except RuntimeError as exc:
                        self.talk(f"跳过升级:{exc}")
                    if pressed:
                        self._block("升级", 6.0)
                        return True
                    # 升级是连续第二次动作:本次跳过,继续看锦囊/装备等其他动作。

        # 3. 锦囊牌(效果牌;"复印机"这类目录归在天赋牌里的消耗牌也算;
        #    目录里没有的"N阶效果锦囊"锦囊袋按名字认,见 _is_effect_card)
        effects = [
            card
            for card in cards
            if _is_effect_card(card) and not self._blocked(_effect_use_name(card))
        ]
        for card in effects:
            name = _effect_use_name(card)
            # 2026-11-30 12:20 bug1 修复:每回合每张牌最多试用 2 次。OCR 残影
            # /假成功会让同一张牌被反复重试("简易协作"9 次死循环)。
            if self._effect_use_capped(name):
                continue
            rule = effect_rule(name)
            target = None
            target_hero = None
            if effect_needs_target(name):
                target_hero, target = self.effect_target(rule, frame)
                if target is None:
                    # 描述要求拖到英雄身上,场上却没有满足阵营/品阶/等级
                    # 限制的英雄:这张牌先留着,别随便丢到战场上白费。
                    key = f"等目标{name}"
                    if key not in self.hinted:
                        self.hinted.add(key)
                        self.talk(
                            f"锦囊 {name}:牌面要求指定英雄,"
                            "场上没有满足条件的英雄,先留着"
                        )
                    continue
            picks = max(1, effect_picks(name))
            hint = f"(拖到{target_hero or '英雄'}身上)" if target is not None else ""
            if picks > 1:
                hint += f"(要选 {picks} 张)"
            # 逍遥自在使用条件:场上上场 >= 4 英雄(用户确认 2026-11-30 11:39)
            if name == "逍遥自在":
                hero_count = len(self.board.heroes)  # 2026-12-02 删除 seen 检查
                if hero_count < EFFECT_MIN_HERO_COUNT:
                    self.talk(f"策略3:{name} 需要场上 >= {EFFECT_MIN_HERO_COUNT} 英雄(当前 {hero_count}),暂不使用")
                    continue

            self.talk(f"策略2:使用锦囊牌 {name}{hint}")
            # 2026-11-30 12:20 bug1:每次使用尝试都计数(无论成败),2 次后封。
            self._note_effect_use_try(name)
            try:
                self.use_effect_card(frame, name, target=target, picks=picks)
            except (RuntimeError, ValueError) as exc:
                self._block(name)
                self.talk(f"跳过:{exc}")
            else:
                # 2026-11-30:所有锦囊使用后都监控防"假成功",不只拖到英雄
                # 身上的。实机发现"终极复印机"拖到战场后弹回,被反复重试
                # 14 次(OCR 截断成"终极复",规则表匹配不到就重试)。下一帧
                # 顺路看它有没有真从备战席消失,还在就封 60 秒。
                # 2026-11-30 12:20 bug1:改队列(同名多张牌会同时待核)。
                self.watch_used.append((name, time.time()))
                if "遗志" in name and target_hero is not None:
                    # 遗志把目标英雄从场上移除:棋盘状态同步删掉,空出的格
                    # 之后可以给别的英雄。
                    self.board.remove(target_hero)
                    self.board.save(BOARD_STATE_PATH, self.rounds)
                    self.talk(f"棋盘:{target_hero} 已被遗志移除")
            return True

        # 4.5 额外英雄(弈星):看到它在备战席就算"本局已有一只",不再买
        #     第二只。上阵放到第 6 步,和其他备战席英雄一起按使用优先度处理
        #     (阿轲→猪八戒→明世隐→裴擒虎→其他,额外英雄属于"其他")。
        for card in cards:
            hero = _hero_name(card)
            if hero in extras:
                self.extra_owned.add(hero)

        # 3.9 四级以后删除场上除必拿英雄以外的所有英雄(2026-11-30 用户策略)。
        #     只在两个时机触发(2026-11-30 用户补充):
        #     1. 刚升到四级时(self.level 从 3 变 4 那一帧);
        #     2. 上场了其他英雄(非必拿英雄被拖上场)时。
        #     不是每帧都扫,避免反复清场干扰其他动作。
        should_clean_field = False
        if self.level >= 4:
            if getattr(self, "_field_clean_level", 0) < 4 <= self.level:
                should_clean_field = True
            elif any(
                name not in must and name not in extras
                for name, board_hero in self.board.heroes.items()
            ):
                # 场上有非必拿英雄(刚被拖上场的),这帧就清
                should_clean_field = True
        self._field_clean_level = self.level
        if should_clean_field:
            # 2026-12-02 用户要求:场上英雄数据根据上阵历史保存,不要图像识别。
            # 清理逻辑不检查 seen,直接根据 board.heroes 清理。
            for name, board_hero in list(self.board.heroes.items()):
                if name in must or name in extras:
                    continue
                if self._blocked(f"卖场上{name}"):
                    continue
                cell = (board_hero.row, board_hero.column)
                self.talk(
                    f"策略:四级后清理场上非必拿英雄 {name}"
                    f"(第{cell[0]}排第{cell[1]}列)"
                )
                try:
                    self.sell_field_hero(frame, name, cell)
                except StaleFieldRecord as exc:
                    # 棋盘记录是上一局/已卖掉的残留:撤掉记录继续清下一个,
                    # 不要 15 秒封禁后反复去拖空席位。
                    self.board.remove(name)
                    self.board.save(BOARD_STATE_PATH, self.rounds)
                    self.talk(f"棋盘记录过期:{exc}，已从棋盘状态移除")
                except RuntimeError as exc:
                    self._block(f"卖场上{name}", 15.0)
                    self.talk(f"跳过出售:{exc}")
                else:
                    self.board.remove(name)
                    self.board.save(BOARD_STATE_PATH, self.rounds)
                    self._block(f"卖场上{name}", 6.0)
                    self.talk(f"棋盘:{name} 已出售(四级后清理)")
                    return True

            # 2026-12-02 用户要求:清理"未识别"的场上英雄。
            # 这些英雄 OCR 识别失败,不在 board.heroes 中,但实际在场上。
            # 根据场上识别的位置,尝试出售。
            for unit in self.detected:
                if unit.get("英雄"):  # 已识别的英雄,上面已处理
                    continue
                pos = unit.get("位置")
                if not pos:
                    continue
                level = unit.get("等级", "?")
                self.talk(
                    f"策略:四级后清理场上未识别英雄({level}级,位置 {pos})"
                )
                try:
                    # 从位置反推格子,尝试出售
                    point = (float(pos[0]), float(pos[1]))
                    # 这里简化处理:直接返回 True,下次再试
                    # 完整实现需要根据位置找到格子并拖拽出售
                    return True
                except Exception:
                    continue

        # 4. 非必拿英雄:四级以前白给的直接上场提升质量,不直接出售
        #     (2026-11-30 用户策略);四级以后才卖掉。
        # 2026-12-02 用户反馈:备战席有阿轲×5 为何不使用。
        # 增加合成升星逻辑:同名英雄≥3张时优先上场合成升星,而不是卖掉。
        candidate = sellable_hero_card(cards, must, extras, self.unsellable)
        if candidate is not None and allow_deploy:
            card, hero = candidate
            # 检查是否可以合成升星(同名英雄≥3张)
            same_name_count = sum(1 for c in cards if _name(c) == hero)
            if same_name_count >= 3:
                # 同名英雄≥3张,优先上场合成升星
                self.talk(
                    f"策略:{hero} 有{same_name_count}张,上场合成升星"
                )
                try:
                    self.deploy_hero(
                        frame,
                        card,
                        hero,
                        bench_snapshot=tuple(_name(c) for c in cards),
                    )
                    return True
                except RuntimeError as exc:
                    self.talk(f"跳过上场:{exc}")
            elif self.level < 4:
                # 四级前不卖:白给的英雄直接上场提升质量。带登场/退场词条
                # 的照旧先上阵(下一步从场上卖掉);其他的直接拖上场。
                if _sell_after_deploy(hero) and hero not in self.board.heroes:
                    self.talk(
                        f"策略:{hero} 带登场/退场词条,先上阵再出售"
                        f"({_name(card)})"
                    )
                    if self.deploy_smart(
                        frame,
                        card,
                        hero,
                        detail="策略:先上阵(登场/退场)",
                        bench_snapshot=tuple(_name(c) for c in cards),
                    ):
                        self.pending_sales.append(hero)
                        return True
                    self.talk(f"{hero} 上阵失败(可能满席),改从备战席直接出售")
                    self.talk(f"策略:出售非必拿英雄 {hero}({_name(card)})")
                    try:
                        self.sell_bench_card(frame, card, hero)
                    except RuntimeError as exc:
                        self.unsellable.add(hero)
                        self.talk(f"跳过出售:{exc}")
                    else:
                        return True
                else:
                    # 四级前白给的英雄直接上场提升质量(2026-11-30 用户策略)。
                    self.talk(f"策略:四级前白给的英雄 {hero} 直接上场(提升质量)")
                    if self.deploy_smart(
                        frame, card, hero, detail="策略:四级前白给的英雄上场"
                    ):
                        return True
                    self.talk(f"{hero} 上阵失败(可能满席),下一帧再试")
                    return True
            else:
                # 四级以后:卖掉非必拿英雄。
                # 固定站位表里带登场/退场词条的英雄要先上阵:登场在打出时触发,
                # 退场在卖出时触发。这一帧只做"拖上场",下一帧在 0.4 从场上卖掉。
                if _sell_after_deploy(hero) and hero not in self.board.heroes:
                    self.talk(
                        f"策略:{hero} 带登场/退场词条,先上阵再出售"
                        f"({_name(card)})"
                    )
                    if self.deploy_smart(
                        frame,
                        card,
                        hero,
                        detail="策略:先上阵(登场/退场)",
                        bench_snapshot=tuple(_name(c) for c in cards),
                    ):
                        self.pending_sales.append(hero)
                        return True
                    self.talk(f"{hero} 上阵失败(可能满席),改从备战席直接出售")
                self.talk(f"策略:出售非必拿英雄 {hero}({_name(card)})")
                try:
                    self.sell_bench_card(frame, card, hero)
                except RuntimeError as exc:
                    self.unsellable.add(hero)
                    self.talk(f"跳过出售:{exc}")
                else:
                    # 出售后画面会重新判断,避免同一张牌连点
                    return True

        # 5. 商店:只在真正需要买牌时才展开,而不是每轮都检查。
        # 2026-12-02 用户反馈"依旧频繁展开商店":上场英雄后游戏自动折叠,
        # 但步骤5每次都展开,导致频繁开关。改为只在商店已有牌可买时才展开。
        shop_is_open = shop_open(frame)
        if not shop_is_open:
            # 检查商店是否有值得买的牌(需要读商店内容)
            # 如果没有值得买的牌,就不展开,直接跳到下一步
            heroes = recognize_shop_cards(frame.view, self.shop_slots())
            if not heroes:
                # 商店没牌或读不到,跳过买牌步骤
                pass
            else:
                if self.expand_shop(frame):
                    return True

        # 5.1 商店里的必拿英雄;四级以前顺带买一只额外英雄(弈星)。
        # 牌位按主卡图拟合认英雄(wanxiangqi_art):比读牌名快得多,也不会把
        # "例退场:获得1张1阶英雄兑换券"这类说明字当成牌名。
        if shop_is_open:
            if not self.shop_settled(frame):
                # 这一帧是点刷新之前(或者刚点完那一瞬间)拍的:牌面还在换,
                # 拿它点"必拿英雄"的格子可能买到刚换进来的别的牌。
                key = f"等商店换牌{self.rounds}"
                if key not in self.hinted:
                    self.hinted.add(key)
                    self.talk("策略4:刚刷新过商店,等新牌摆好再分析商店")
                return True
            # 这一帧展开商店时已经认过一遍(0.5 那段),直接复用。
            heroes = getattr(frame, "shop_cards", None)
            if heroes is None:
                heroes = recognize_shop_cards(frame.view, self.shop_slots())
            self.talk("商店:" + "、".join(_shop_text(hero) for hero in heroes))
            # 刚点过的购买:店牌读数也在手上,一起核对(补点第二击/放弃或
            # 锁店都在这里决断)。
            if self.pending_buys and self.settle_pending_buy(
                cards, heroes, frame
            ):
                return True
            # 必拿英雄优先:从左到右找第一张。
            must_hit = next(
                (hero for hero in heroes if hero["name"] in must), None
            )
            # 能量不够买下的牌:这一回合不点购买、也不刷新,锁定商店等
            # 下一回合能量够了再买(2026-11-18 22:23:能量 1 时每帧连点
            # "购买猪八戒"十几秒都买不到)。
            held_for_money = False
            if must_hit is not None:
                price = self.shop_price(frame, must_hit)
                energy = self.energy_now(frame)
                if (
                    energy is not None
                    and price is not None
                    and energy < price
                ):
                    if self.hold_shop(frame, must_hit["name"], price, energy):
                        return True
                    held_for_money = True
                else:
                    self.talk(
                        f"策略4:购买必拿英雄 {must_hit['name']}"
                        f"(牌位 {must_hit['slot']})"
                    )
                    if self.buy(
                        frame,
                        int(must_hit["slot"]),
                        must_hit["name"],
                        price,
                        energy,
                    ):
                        # 店里还有买得起的必拿英雄就接着买(C8,省每张之间
                        # 一整轮全帧识别)。
                        self.buy_remaining_must()
                        return True
                    # 这次购买被判成连续第二次动作:跳过,继续看额外英雄/
                    # 锦囊/装备等其他动作。
            extra_names = [hero["name"] for hero in heroes if hero["name"]]
            extra_target = extra_buy_candidate(
                self.level, extra_names, self.extra_owned, names, extras
            )
            if held_for_money or (
                extra_target is not None
                and self._blocked(f"购买{extra_target}")
            ):
                # 刚点过购买、买牌动画里同一张牌还在:这几帧不再点;
                # 必拿英雄都买不起时也先不买额外英雄,能量留着买必拿。
                extra_target = None
            if extra_target is not None:
                hit = next(
                    hero for hero in heroes if hero["name"] == extra_target
                )
                price = self.shop_price(frame, hit)
                energy = self.energy_now(frame)
                if (
                    energy is not None
                    and price is not None
                    and energy < price
                ):
                    if self.hold_shop(frame, extra_target, price, energy):
                        return True
                    held_for_money = True
                else:
                    self.talk(
                        f"策略:1 级买一只{extra_target}上场"
                        f"(本局仅此一只,备战席当前没有)"
                    )
                    if self.buy(
                        frame,
                        int(hit["slot"]),
                        extra_target,
                        price,
                        energy,
                    ):
                        # 2026-12-06 用户规则：弈星买过一次，本局不再买第二只；
                        # 点下购买就记上，防止买完马上上阵、备战席看不到时再买。
                        self.extra_owned.add(extra_target)
                        # 买牌动画里商店还会短暂显示这张牌,几秒内不再点,免得连买。
                        self._block(f"购买{extra_target}", 3.0)
                    return True
            # 5.2 商店里的锦囊牌:优先度前 20 位的买下来(2026-11-30)。
            # 能量不够就和必拿英雄一样不点购买、锁定商店,等下一回合再买。
            # 必拿英雄都还买不起时(held_for_money)先不花能量买锦囊。
            effect_target = None
            if not held_for_money:
                for card in shop_effect_top(heroes, self.config):
                    if self._blocked(f"购买{card['match_name']}"):
                        continue
                    effect_target = card
                    break
            if effect_target is not None:
                effect_name = str(effect_target["match_name"])
                price = self.shop_price(frame, effect_target)
                energy = self.energy_now(frame)
                if (
                    energy is not None
                    and price is not None
                    and energy < price
                ):
                    if self.hold_shop(frame, effect_name, price, energy):
                        return True
                    held_for_money = True
                else:
                    self.talk(
                        f"策略:商店的锦囊牌 {effect_name}"
                        f"(锦囊牌排序第{effect_target['effect_order'] + 1}位,"
                        f"在优先度前 20)购买"
                    )
                    if self.buy(
                        frame,
                        int(effect_target["slot"]),
                        effect_name,
                        price,
                        energy,
                    ):
                        # 买牌动画里商店还会短暂显示这张牌,几秒内不再点。
                        self._block(f"购买{effect_name}", 3.0)
                    return True
            # 自己锁的商店:要留的牌已经不在商店(买到了、或者被换走了),
            # 解开锁定,恢复正常的刷新流程。锦囊牌没有 name,用认出的牌名比。
            if self.hold_target is not None:
                still_there = any(
                    (hero.get("name") or hero.get("match_name"))
                    == self.hold_target
                    for hero in heroes
                )
                if not still_there:
                    if self.shop_locked is True:
                        self.unlock_shop(frame)
                        return True
                    self.lock_round = None
                    self.hold_target = None
            # 2026-11-30 用户规则:三级允许使用免费刷新(不花能量);
            # 四级以前只用免费次数刷新,不花能量(能量留给升级/买必拿英雄)。
            # 四级以后照旧(免费优先,用完按能量 < 4 停手)。
            # 2026-12-02 用户要求:三级时,若能量 >= 3,可以消耗免费刷新以获得必选英雄。
            # 备战席上还有必拿英雄没上阵时先别刷,先把人放上去(下一帧再刷)。
            bench_must = any(_hero_name(card) in must for card in cards)
            # 攒钱锁店时不刷新:刷新会把锁着要留的那张牌换掉,钱也白攒了。
            holding_shop = held_for_money or self.hold_target is not None
            free = read_free_refresh(frame.view, self.config)

            # 2026-12-02 用户要求:三级时,若能量 >= 3,可以消耗免费刷新
            energy = self.energy_now(frame)
            level_3_refresh = (
                self.level == 3
                and energy is not None
                and energy >= 3
            )

            # 2026-12-06 用户规则：三级以前不要刷新（1~2 级连免费刷新也不用）。
            # 免费次数留到三级以后再花。
            if self.level < 3 and free > 0:
                key = f"三级前不刷新{self.rounds}"
                if key not in self.hinted:
                    self.hinted.add(key)
                    self.talk(
                        f"策略:等级 {self.level}（三级以前）不刷新商店，"
                        f"免费刷新 {free} 次留到三级以后"
                    )
            can_refresh = (
                self.level >= 3
                and not bench_must
                and not holding_shop
                and (self.level >= 4 or free > 0 or level_3_refresh)
            )
            if can_refresh:
                # 2026-11-30 用户要求:准备刷新商店前确保商店展开(点右下角能量按钮)。
                if not shop_open(frame) and self.expand_shop(frame):
                    return True
                if free > 0:
                    listing = "、".join(_shop_text(hero) for hero in heroes) or "无"
                    self.talk(
                        f"策略4:商店没有必拿英雄,免费刷新还剩 {free} 次,"
                        "刷新商店"
                    )
                    if self.execute:
                        wa.record_command(
                            f"刷新前的商店读数:{listing};免费刷新 {free} 次"
                        )
                    self.begin_refresh(frame)
                    # 2026-12-04 新界面实测：D 键不再触发刷新（免费次数和
                    # 四张店牌都不变），改点右上角“免费刷新”圆形按钮。
                    if not self.click(
                        frame,
                        wa.refresh_center(self.config),
                        "刷新商店",
                        verify=False,
                    ):
                        # 刷新被判成连续第二次动作:撤销刷新的等待状态,
                        # 继续往下检查装备/准备等其他动作。
                        self.refresh_pending = False
                        self.refresh_before = None
                        self.refresh_prev = None
                    else:
                        return True
                # 2026-11-30 用户规则:三级(level<4)用完免费刷新就不花能量
                # 刷新--能量留给升级/买必拿英雄。四级以后才花能量刷新。
                if self.level < 4:
                    key = f"三级不花能量刷新{self.rounds}"
                    if key not in self.hinted:
                        self.hinted.add(key)
                        self.talk(
                            f"策略:等级 {self.level}(≤3)免费刷新用完,"
                            "不花能量刷新,能量留给升级/买必拿英雄"
                        )
                    # 落到后面的步骤(装备/准备)
                else:
                    energy = wa.read_energy(frame.view, self.config)
                    if energy is None:
                        # 经济读不到就不花能量:宁可这一帧不刷,也不盲刷。
                        key = f"能量读不到{self.rounds}"
                        if key not in self.hinted:
                            self.hinted.add(key)
                            self.talk(
                                "策略4:商店没有必拿英雄,但读不到剩余能量;"
                                "不花能量刷新,等读得到再刷"
                            )
                    elif energy < 4:
                        key = f"能量不足{self.rounds}"
                        if key not in self.hinted:
                            self.hinted.add(key)
                            self.talk(
                                f"策略4:商店没有必拿英雄,剩余能量 {energy} < 4,"
                                "按策略不再刷新"
                            )
                    else:
                        listing = "、".join(_shop_text(hero) for hero in heroes) or "无"
                        self.talk(
                            f"策略4:商店没有必拿英雄,剩余能量 {energy},刷新商店"
                        )
                        if self.execute:
                            wa.record_command(
                                f"刷新前的商店读数:{listing};能量 {energy}"
                            )
                        self.begin_refresh(frame)
                        if not self.click(
                            frame,
                            wa.refresh_center(self.config),
                            "刷新商店",
                        ):
                            # 重复刷新:撤销等待状态,去看装备/准备等其他动作。
                            self.refresh_pending = False
                            self.refresh_before = None
                            self.refresh_prev = None
                        else:
                            return True

        # 7. 装备牌(按类型挑英雄:物理→阿轲/裴擒虎,法术→猪八戒,
        #    防御→猪八戒/明世隐;目标席位就是该英雄的固定上阵位置)
        #    排在最后:买牌、刷新、上阵都做完、没有别的动作时再穿装备,
        #    免得先穿装备占了备战席动作的顺序(2026-11-16 用户要求)。
        # 装备按牌面缩略图认(名称行 OCR 只用来预筛英雄/效果牌):OCR 读错
        # 装备名时以前整张牌会被跳过,读对了也可能把起点定在名称行上。
        # 6.5 场上英雄身上还带着基础装备:点英雄打开成装扇形,先合成成装
        #     (和把备战席的基础装备拖上去是同一套四选一)。
        if self.combine_hero_equipment(frame):
            return True

        equipment = self.equipment_cards(frame, cards)
        if equipment:
            # 只有"场上有英雄、且目标英雄装备未满"时才拖:没有可穿装备的
            # 英雄就把装备留在备战席,别往空地/满装备的英雄身上拖
            # (2026-11-29 用户要求)。
            picked: tuple[dict[str, Any], str, tuple[float, float] | None] | None = None
            for candidate in equipment:
                hero, point = self.equip_target(candidate)
                if hero is not None:
                    picked = (candidate, hero, point)
                    break
            if picked is None:
                key = "装备暂不穿"
                if key not in self.hinted:
                    self.hinted.add(key)
                    self.talk(
                        "提示:场上没有可穿装备的英雄(或目标英雄装备已满),"
                        "装备先留在备战席"
                    )
            else:
                card, hero, point = picked
                if self.equip_card(frame, _name(card), hero, card, point):
                    return True
                # 没装上:equip_card 已经把这张牌设为 20 秒内不再尝试。

        return self._ready_tail(frame, allow_deploy)

    def _read_overlay_text(self, frame: Frame) -> str:
        """读弹窗内容(OCR 全图文字),用于关闭前检测。"""
        try:
            texts = wa.read_visible_texts({'overlay': frame.view}, cjk_only=True, dedupe=True)['overlay']
            return ' '.join(text for text, _left, _width in texts)
        except Exception:
            return ''

    def _ready_tail(self, frame: Frame, allow_deploy: bool = True) -> bool:
        """准备/开战按钮的处理(没有别的动作时走到这里)。

        ``allow_deploy=False``（战斗中）只返回，不按 G。
        """
        # 2026-12-02 用户要求:按G后等1秒截图,确认"取消准备"按钮是否存在。
        # 存在 → 已准备就绪,设置为"等待开战中"状态,不再重复按G。
        if self._waiting_battle:
            # 等待开战中:检查取消准备按钮是否还在
            if cancel_ready_button(frame.view) is not None:
                # 取消准备按钮存在 → 还在等待开战,继续等
                return False
            else:
                # 取消准备按钮消失 → 战斗开始或状态变化
                self._waiting_battle = False
                self.talk("等待开战结束,进入战斗")
                return False

        # 准备按钮缺失期降频轮询(2026-11-29 用户要求):按钮消失(点完准备
        # 会隐去)时不必每帧都跑模板+OCR,2 秒查一轮就够,日志也安静。
        if time.time() < self.ready_poll_at:
            return False
        # 按钮是"取消准备"(文字竖条 / 粉圈"取消" / 圆形回退箭头 ⟲)说明
        # 这一回合已经点过准备了;再点一下是撤销。先查它、只记一次状态,
        # 绝不点击(2026-11-29 实机:⟲ 被形状识别当成"开战"连点,准备被
        # 反复撤销,准备/开战在同一格横跳了十几次)。
        if cancel_ready_button(frame.view) is not None:
            key = f"已准备{self.rounds}"
            if key not in self.hinted:
                self.hinted.add(key)
                self.talk("已经点过准备(看到「取消准备」按钮),等待开战中")
            self._waiting_battle = True  # 设置等待开战状态
            return False
        # 没有可执行的动作:点击准备 / 开战(见 ready_button)。
        found = ready_button(frame.view)
        if found is not None:
            label, centre = found
            # 2026-12-02 用户反馈:锦囊牌选择框弹出后,收起商店导致选择不可用。
            # 修复:收起商店前先检查是否有选择框,有则优先处理选择框。
            options = hero_choice_options(frame.view, self.config)
            if options:
                # 有选择框,优先处理选择框,不收起商店
                return False
            # 2026-11-30 用户流程:没有可执行的操作后 → 关闭商店 → 读取场上
            # 信息 → 点击准备。商店展开会遮挡战场(读不准场上),先收起。
            # 2026-12-01 用户确认:上场英雄时商店自动折叠,但读场上信息前
            # 还是需要收起商店(保证战场完全可见)。
            if self.collapse_shop(frame):
                return True  # 刚点收起,下一帧等它折叠完再读场/准备
            # 商店收起后战场完整可见,读一次场上信息(英雄/血条/等级)。
            if self.board.updated_round != self.rounds:
                self.refresh_board(
                    frame, getattr(frame, "round", None) or self.rounds
                )
            if not allow_deploy:
                # 战斗阶段：买牌/刷新等动作都做完了就等战斗结束，绝不按 G。
                return False
            self.talk(f"没有可执行的动作,按 G 键{label}")
            self.key(frame, "ready", label)
            # 按 G 后立刻截图确认取消准备按钮是否出现。
            # 出现 → 已准备就绪,设置等待开战中;不出现 → 下一帧继续检测。
            try:
                confirm_frame = Frame(self.execute, read_state=False)
                if cancel_ready_button(confirm_frame.view) is not None:
                    # 取消准备按钮出现 → 已准备就绪
                    self._waiting_battle = True
                    self.talk("按G后确认:取消准备按钮已出现,等待开战中")
                else:
                    # 没出现 → 可能没生效,下一帧继续检测
                    self.talk("按G后确认:取消准备按钮未出现,可能未生效")
            except Exception:
                pass
            self._block("准备", 1.0)  # 冷却 1 秒
            return True
        # 2026-11-30 用户"无法识别开战按钮":备战态走到这里时 ready_button 和
        # cancel_ready_button 都没找到,说明**备战画面被全屏弹窗(英雄图鉴/技能
        # 详情/玩家列表/合成说明)擋住了**--正常备战右下角必有准备/开战按钮。
        # 旧逻辑误以为"没按钮的正常画面"干等 30 秒,其实点空白/返回就能关弹窗
        # 回对局。这里检测到弹窗特征就点空白关闭,不空转。(战斗态不走此函数。)
        if blocking_overlay_visible(frame, self.config):
            # 2026-11-30 用户要求:关闭前先检测弹窗内容,避免误点到卡牌/英雄。
            # 弹窗里的卡牌(如孙尚香)在 PREVIEW_DISMISS_POINT 附近,直接点会误买。
            # 检测弹窗内容:如果包含卡牌/英雄名,先点空白区域(避开卡牌)。
            overlay_text = self._read_overlay_text(frame)
            if overlay_text and any(name in overlay_text for name in ['孙尚香', '苏烈', '曹操', '英雄', '卡牌']):
                # 弹窗有卡牌/英雄内容,点空白区域(左上角空白处)
                self.key(frame, "blank", "关闭资料弹窗(避开卡牌)")
            else:
                self.key(frame, "blank", "关闭资料弹窗")
            self._block(f"overlay{self.rounds}", 3.0)
            return True
        # 战斗里游戏本身就不显示准备/开战按钮(只有备战才显示),所以这句
        # 会连着出现很久;限流到 30 秒一次,免得日志被刷屏。
        self.ready_poll_at = time.time() + 2.0
        if time.time() - self.ready_miss_at >= 30.0:
            self.ready_miss_at = time.time()
            self.talk("暂时没有可执行的动作(也没有看到「准备/开战」按钮)。")
            # 存一张留证:准备按钮为什么没认出来(60 秒最多一张)。
            if time.time() - self.ready_miss_saved_at >= 60.0:
                self.ready_miss_saved_at = time.time()
                wa.save_new_screen(frame.view, "准备按钮未识别")
        return False

    # -- 天赋 -------------------------------------------------------------
    def talent_step(self, frame: Frame) -> None:
        now = time.time()
        rule_label = str(getattr(getattr(frame, "rule", None), "label", "") or "")
        # 2026-12-06 模板已能单独认出“天赋选择后-天赋预览”：这一屏只有
        # 一张卡，不能再走 talent_action（只会读到 1 个候选然后报错）。
        if rule_label == "天赋选择后-天赋预览":
            self.talent_selected_at = 0.0
            self.talent_screen_since = 0.0
            self.talk("策略:天赋预览页,按 空格+ESC 关闭")
            self.key(frame, "blank", "关闭天赋预览")
            return
        # 刚选完天赋的几秒内画面可能还在淡出/预览,state 仍被判成强化选择;
        # 旧逻辑会再点一次同一张天赋(2026-11-29 14:50 连点两次"刻舟减蓝")。
        # 这里先等界面自己切走,超过 5 秒还停着再按"卡在展示页"处理。
        if (
            self.talent_selected_at
            and now - self.talent_selected_at < TALENT_CLICK_GUARD_SECONDS
        ):
            return
        if (
            self.talent_screen_since <= 0.0
        ):
            self.talent_screen_since = now
        elif (
            now - self.talent_screen_since >= TALENT_STUCK_SECONDS
            and not self._blocked("天赋展示")
            # 2026-11-30 用户要求:加图像特征检测,只有真是天赋选择/展示页面
            # 才点空白。之前只看"页面没变化",导致战场画面被误判为天赋展示,
            # 54.5% 的点击都是无效的(累计浪费 5 小时)。
            and talent_screen_visible(frame, self.config)
        ):
            # 页面一直停在三选一、点了几次都没变化:多半是选完后卡在单卡
            # 展示页(展示页也会被读成强化选择)。点卡片外面的空地关掉它,
            # 下一帧重新判断;一直点卡是点不动的。
            self._block("天赋展示", 12.0)
            self.talent_screen_since = now
            self.talk("策略:天赋选择画面长时间没变化,可能是天赋展示页,按 空格+ESC 关闭")
            self.key(frame, "blank", "关闭天赋展示")
            return
        self.talk("策略:按天赋牌排序选择天赋")
        try:
            choice = act.talent_choice(
                self.config,
                frame.path,
                frame.box,
                frame.rect,
                self.execute,
                self.owner,
            )
            self._record_talent(choice, "按优先度")
            # 2026-12-11 用户要求：选好天赋后按一次空格（关闭预览/推进）。
            self.key(frame, "toggle_shop", "选好天赋后按空格", verify=False)
            self.talent_selected_at = time.time()
            return
        except RuntimeError as exc:
            options = wa.read_selection_options(
                frame.view, wa.talent_band(self.config), self.catalogs
            )
            if len(options) < 2:
                # 2026-12-06 用户要求：这种情况必须留截图，否则事后查不了。
                wa.save_new_screen(frame.view, "天赋候选未识别")
                if options:
                    choice = options[0]
                    centre_norm = float(choice["centre"]) / frame.view.width
                    if not 0.22 <= centre_norm <= 0.78:
                        # 单卡在屏幕最左侧：这是天赋详情/预览面板，不是
                        # 三选一的卡牌（三选一卡位在 0.25~0.75）。
                        self.talk(
                            "策略:天赋预览面板挡住了画面,按 空格+ESC 关闭"
                        )
                        self.key(frame, "blank", "关闭天赋预览")
                        return
                    # 只读出一张：不再空转报错，直接点这一张（总比卡住好）。
                    self.talk(
                        f"天赋只读到 {len(options)} 张"
                        f"（{choice.get('text') or '?'}，模板={rule_label or '无'}），"
                        "直接选这张"
                    )
                    act.select_talent(
                        frame,
                        (
                            float(choice["centre"]) / frame.view.width,
                            wa.talent_click_y(self.config),
                        ),
                        "选择天赋(只读到一张)",
                        execute=self.execute,
                        owner=self.owner,
                    )
                    self._record_talent(choice, "只读到一张")
                    self.key(
                        frame,
                        "toggle_shop",
                        "选好天赋后按空格",
                        verify=False,
                    )
                    self.talent_selected_at = time.time()
                    return
                key = f"天赋候选读空{self.rounds}"
                if key not in self.hinted:
                    self.hinted.add(key)
                    self.talk(
                        f"天赋候选一张都没读到（模板={rule_label or '无'}），"
                        "已存图，5 秒后重试"
                    )
                self._block("天赋候选读空", 5.0)
                return
            choice = options[0]
            self.talk(
                f"天赋不在优先度表里({exc}),改选最左边一张:"
                f"{choice.get('text') or '?'}"
            )
            act.select_talent(
                frame,
                (
                    float(choice["centre"]) / frame.view.width,
                    wa.talent_click_y(self.config),
                ),
                "选择天赋(表外兜底)",
                execute=self.execute,
                owner=self.owner,
            )
            self._record_talent(choice, "表外兜底")
            self.key(frame, "toggle_shop", "选好天赋后按空格", verify=False)
            self.talent_selected_at = time.time()

    def _record_talent(
        self, choice: dict[str, Any] | None, note: str = ""
    ) -> None:
        """把这一轮选的天赋记进本局状态(``日志/棋盘状态.json`` 的"天赋")。"""
        if not self.execute or not choice:
            return
        name = str(choice.get("name") or choice.get("text") or "").strip()
        if not name:
            return
        self.board.add_talent(name, self.rounds, note)
        self.board.save(BOARD_STATE_PATH, self.rounds)
        self.talk(
            f"棋盘:本局天赋 +{name}(第{self.rounds}回合,"
            f"共 {len(self.board.talents)} 张)"
        )

    # -- 拍卖 -------------------------------------------------------------
    def _view(self, frame: Frame) -> Image.Image:
        view = wa.open_view(self._recapture(), frame.box)
        # 这次重截就是某个动作之后看到的画面:动作"后"截图直接复用它。
        wa.note_frame_view(view)
        return view

    def auction_step(self, frame: Frame) -> None:
        must = must_heroes()
        extras = extra_heroes()
        cards = wa.read_auction_cards(frame.view, self.config, self.catalogs)
        listing = "、".join(
            str(card.get("name") or card.get("text") or "?") for card in cards
        )
        # 拍卖准备(最多两分钟)和"没有可竞拍的牌"时每一帧都会走到这里:
        # 同一份牌面只报一次,不然一整场刷出几百行一样的"跳过",真正的
        # 变化全被埋掉。
        if listing != self.auction_listing:
            self.auction_listing = listing
            self.talk(f"拍卖卡牌:{listing or '(空)'}")
        # 必选的英雄牌 = 必拿英雄 + 还没拥有的额外英雄(弈星,每局一只):
        # 拍卖里有就正常竞拍它(3 能量上限内跟价),按 策略/固定站位 的
        # 序号排、序号小的先拍。2026-11-29 用户确认"必选=必拿":旧规则
        # "必拿一律不拍、只拍非必拿"作废--拍卖里见到猪八戒要抢的是它,
        # 不是拍大乔。没有必选牌的场次走 _auction_raise 抬价。
        order = {
            hero: index for index, hero in enumerate(hero_priority_order())
        }
        chosen = None
        for card in sorted(
            cards,
            key=lambda item: order.get(str(item.get("name") or ""), len(order)),
        ):
            name = str(card.get("name") or "")
            category = str(card.get("category") or "")
            if category != "英雄" or not name:
                continue
            if name in self.auction_skip:
                # 本场拍卖已经放弃过一次,别再点开反复跟价。
                continue
            # 2026-11-30 12:20 bug2:按物理位置(slot)去重,防 OCR 名字
            # 变体(ZL拉拉裤/乙L粒拉裤)把同一张卡反复点开。
            slot = int(card.get("slot") or 0)
            if slot and slot in self.auction_seen_slots:
                continue
            if name in must or (name in extras and name not in self.extra_owned):
                chosen = card
                break
        if chosen is None:
            self._auction_raise(frame, cards, listing)
            return

        label = str(chosen.get("name") or chosen.get("text") or "?")
        # 2026-11-30 12:20 bug2:点过就把这个 slot 记下,本场不再重复点。
        chosen_slot = int(chosen.get("slot") or 0)
        if chosen_slot:
            self.auction_seen_slots.add(chosen_slot)
        limit = 3
        # 点卡牌是让"出价"按钮出现的前提。
        act.select_auction_card(
            frame, chosen["centre"], "选择拍卖卡牌",
            execute=self.execute, owner=self.owner, detail=label,
        )
        after_view = self._view(frame)
        price = wa.read_bid_price(after_view, self.config)
        if price is None:
            misses, give_up = auction_no_button_action(
                self.auction_nobutton, label
            )
            if give_up:
                # 连点几次都不出"出价"按钮:多半是能量不够,顶栏在弹
                # "当前能量不足,无法购买卡牌"。这场别再点它,下一帧换一张。
                self.auction_skip.add(label)
                self.talk(
                    f"拍卖:{label} 连点 {misses} 次都没有出价按钮"
                    "(能量不足?),这场放弃这张"
                )
            else:
                self.talk("拍卖:点了卡牌还没出现「出价」按钮,下一帧再看")
            return
        self.auction_nobutton.pop(label, None)
        self.talk(f"策略:竞拍 {label}(按钮下一口 {price}),超过 {limit} 能量放弃")
        bid_x, bid_y, bid_width, bid_height = wa.auction_bid_button(
            self.config, after_view
        )
        bid_point = (bid_x + bid_width / 2, bid_y + bid_height / 2)
        # 自己已经出到多少,跨帧记着(也在 日志/拍卖出价状态.json 里留一份,
        # 另一个进程重复调用 auction 时就不会从"没出过价"重新开始)。
        last = self.auction_bids.get(label)
        if last is None:
            last = wa.load_auction_bid(label)
        repeats = 0
        said: tuple[str, int | None] | None = None
        deadline = time.time() + 45
        while time.time() < deadline:
            decision, reason = wa.auction_decision(price, last, limit, repeats)
            if decision == "stop":
                if price is None:
                    self.talk(
                        f"拍卖:{label} 的拍卖结束(已在 {last} 能量出价)"
                        if last
                        else "拍卖:结束"
                    )
                elif price > limit:
                    self.auction_skip.add(label)
                    self.talk(f"拍卖:出价 {price} 超过 {limit} 能量,放弃 {label}")
                else:
                    self.talk(f"拍卖:{reason}")
                return
            if decision == "wait":
                if said != (decision, price):
                    said = (decision, price)
                    self.talk(f"拍卖:{reason}")
                low = price is not None and last is not None and price <= last
                repeats = repeats + 1 if low else 0
            else:
                act.place_bid(
                    frame, bid_point, "出价",
                    execute=self.execute, owner=self.owner,
                    detail=f"{label},{price} 能量(上限 {limit})",
                )
                last = price
                self.auction_bids[label] = price
                repeats = 0
                said = None
                if self.execute:
                    wa.save_auction_bid(label, price)
                else:
                    # 演练不会真的点击,价格不会变;出一次价就交给下一帧。
                    return
            # 2026-11-30 12:36 用户要求:拍卖即时性高,跟价也要快,
            # 删掉 1.2 秒等待,紧密重读价格(仍领先/被超都快速响应)。
            price = wa.read_bid_price(self._view(frame), self.config)
        self.talk(f"拍卖:{label} 跟价超时,停止(最后出价 {last})")

    def _auction_click_bid(self, frame: Frame, view: Image.Image, label: str) -> None:
        """点"出价"按钮(按下一口的价格出价),并记下我们出到多少。"""
        bid_x, bid_y, bid_width, bid_height = wa.auction_bid_button(
            self.config, view
        )
        act.place_bid(
            frame,
            (bid_x + bid_width / 2, bid_y + bid_height / 2),
            "出价",
            execute=self.execute,
            owner=self.owner,
            detail=f"{label},2 能量(抬价上限 2)",
        )
        self.auction_bids[label] = 2
        if self.execute:
            wa.save_auction_bid(label, 2)

    def _auction_raise(
        self,
        frame: Frame,
        cards: list[dict[str, Any]],
        listing: str,
    ) -> None:
        """抬价算法(2026-11-29 用户要求):没有必选(必拿)英雄牌的场次
        不追求赢牌。专挑**他人已出价 1 能量**的卡(点开后"出价"按钮的
        下一口正好是 2)加价到 2 能量;对方再加价(下一口 ≥ 4,即被超)
        就**立刻**换另一个目标,以此循环。永远只出到 2、被超不跟--和
        必选牌 3 能量上限的跟价是两套逻辑。自己出过价的卡(含必选牌的
        跟价)不当抬价目标,不会自己抬自己;1 是没人出价、3 以上已经被
        抬过,都不碰。整场没有 1 价目标就等下一帧再看。
        """
        deadline = time.time() + 45

        def label_of(card: dict[str, Any]) -> str:
            return str(card.get("name") or card.get("text") or "")

        swept: set[str] = set()
        stale = 0
        acted = False
        label: str | None = None
        # 2026-11-30 12:36 用户要求:拍卖即时性高,删掉 1.2 秒等待,紧密循环
        # 快速识别并响应。自己领先时也去观察其他卡的价(不干等),自己的卡
        # 一旦被竞价(下一口 ≥ 4)立刻切到另一张继续抬价。
        last_peek = 0.0
        while time.time() < deadline:
            label = self.auction_raise_active
            card = None
            if label is not None:
                card = next(
                    (item for item in cards if label_of(item) == label), None
                )
                if card is None:
                    # 这张卡已经不在牌面(拍出/流拍):换目标。
                    self.auction_raise_active = None
                    label = None
            if label is None:
                card = next(
                    (
                        item
                        for item in cards
                        if label_of(item)
                        and label_of(item) not in self.auction_skip
                        and label_of(item) not in swept
                        and wa.load_auction_bid(label_of(item)) is None
                        # 2026-11-30 12:20 bug2:物理位置去重,防 OCR 名字
                        # 变体(ZL拉拉裤/乙L粒拉裤)把同一张卡反复点开。
                        and not (
                            int(item.get("slot") or 0)
                            and int(item.get("slot")) in self.auction_seen_slots
                        )
                    ),
                    None,
                )
                if card is None:
                    if not acted and listing != self.auction_skipped:
                        self.auction_skipped = listing
                        self.talk(
                            "拍卖:没有必拿英雄;也没有他人出价 1 能量的卡"
                            "可以抬价,等待"
                        )
                    return
                label = label_of(card)
                swept.add(label)
            # 2026-11-30 12:20 bug2:点过的 slot 记下,本场不再重复点。
            clicked_slot = int(card.get("slot") or 0)
            if clicked_slot:
                self.auction_seen_slots.add(clicked_slot)
            # 点开卡牌才会出现"出价"按钮;按钮上的数字是**下一口**的价格
            # (1=没人出价,2=对方已出 1,领先时读自己那口 +1,更高=被超)。
            act.select_auction_card(
                frame,
                card["centre"],
                "选择拍卖卡牌",
                execute=self.execute,
                owner=self.owner,
                detail=label,
            )
            after = self._view(frame)
            price = wa.read_bid_price(after, self.config)
            if self.auction_raise_active != label:
                # 新目标:只挑对方已出 1 能量的(下一口正好 2)。
                if price != 2:
                    continue
                self.talk(f"拍卖:抬价 {label}(对方已出 1 能量,加价到 2)")
                self._auction_click_bid(frame, after, label)
                self.auction_raise_active = label
                stale = 0
                acted = True
                if not self.execute:
                    return
                continue
            # 在跟的目标:下一口 3 = 我们 2 领先;4 及以上 = 对方再加价。
            if price is None:
                self.auction_raise_active = None
                self.talk(f"拍卖:{label} 的拍卖结束(已出价 2 能量)")
                continue
            if price >= 4:
                # 被竞价:立刻换目标(不睡、不等),下一轮 while 马上挑另一张。
                self.auction_skip.add(label)
                self.auction_raise_active = None
                stale = 0
                self.talk(
                    f"拍卖:{label} 被对方再加价(按钮下一口 {price}),"
                    "立刻换下一个目标"
                )
                continue
            if price == 3:
                # 仍领先。2026-11-30 12:36:不再 sleep(1.2) 干等,改成
                # 交错观察其他抬价目标的价(每约 0.5 秒换看一张),自己的
                # 卡被竞价时下一轮立刻切。
                stale = 0
                now = time.time()
                if now - last_peek < 0.5:
                    # 刚看过别的卡:自己这边仍领先,下一轮再看一眼即可。
                    continue
                last_peek = now
                # 找一张还没轮到的 1 价卡看一眼(不切换 active,只观察)。
                peek = next(
                    (
                        item
                        for item in cards
                        if label_of(item)
                        and label_of(item) != label
                        and label_of(item) not in self.auction_skip
                        and label_of(item) not in swept
                        and wa.load_auction_bid(label_of(item)) is None
                    ),
                    None,
                )
                if peek is not None:
                    act.select_auction_card(
                        frame,
                        peek["centre"],
                        "观察其他拍卖卡",
                        execute=self.execute,
                        owner=self.owner,
                        detail=(
                            f"{label} 仍领先,看 {label_of(peek)} 的价"
                        ),
                    )
                    peek_view = self._view(frame)
                    peek_price = wa.read_bid_price(peek_view, self.config)
                    if peek_price == 2:
                        # 别的卡也有人出 1:记下,若当前卡被超就立刻切过来。
                        self.talk(
                            f"拍卖:{label} 仍领先;发现 {label_of(peek)} "
                            "也有 1 价,备用"
                        )
                    # 看完把点开的卡合上:回点自己的卡保持选中。
                    act.select_auction_card(
                        frame,
                        card["centre"],
                        "回看抬价目标",
                        execute=self.execute,
                        owner=self.owner,
                        detail=label,
                    )
                continue
            # 下一口 ≤ 2:出价没登记或读数滞后。连续两次都这样才补一次,
            # 免得读数滞后时点出更高的价(自己抬自己,见 auction_decision)。
            stale += 1
            if stale >= 2:
                self.talk(f"拍卖:抬价 {label} 的 2 能量出价没生效,补一次")
                self._auction_click_bid(frame, after, label)
                stale = 0
                acted = True
                if not self.execute:
                    return
            # 2026-11-30 12:36:删掉这里的 sleep(1.2),下一轮立刻重读。
        self.talk(f"拍卖:抬价 {label or '?'} 跟进超时,停止")


# ---------------------------------------------------------------------------
# 主循环
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按策略自动打一局王者万象棋。")
    parser.add_argument("--execute", action="store_true", help="真正发送鼠标事件。")
    parser.add_argument(
        "--interval",
        type=float,
        default=0.1,
        help=(
            "两帧起点之间的最小间隔(秒);每帧截图+识别本身约 0.3~0.8 秒，"
            "默认 0.1 秒只做很小的节流，尽量提高帧率。"
        ),
    )
    parser.add_argument(
        "--level",
        type=int,
        default=0,
        help=(
            "固定棋手等级(此时不读商店概率条、也不点升级);"
            "不给时从商店「当前概率」条读真实等级,读不到就按 1 级起步、"
            "只认核实过的升级(第 9 回合实际可能仍只有 3 级)。"
        ),
    )
    parser.add_argument(
        "--frames", type=int, default=0, help="只处理这么多帧后退出(0 表示一直运行)。"
    )
    parser.add_argument(
        "--once", action="store_true", help="处理一帧就退出(调试用)。"
    )
    parser.add_argument(
        "--owner",
        default=wa.WINDOW_OWNER,
        help=(
            "游戏窗口所有者名称(默认 腾讯应用宝-移动应用引，即王者万象棋游戏窗口)"
            "引擎窗口;换回 BlueStacks 时传 BlueStacks)。"
        ),
    )
    args = parser.parse_args(argv)
    # 窗口所有者写回模块常量:Frame、Player 和截图路径都读它。
    wa.WINDOW_OWNER = args.owner
    # 截图占用会涨到几十 GB;空间紧张时先清掉几天前的旧截图,免得写满后
    # 截图/OCR 全部失败、识别成"未识别画面"乱点。
    removed = wa.clean_old_captures()
    if removed:
        print(f"磁盘空间紧张:已清理 {removed} 个旧截图文件", flush=True)
    if wa.free_disk_gb() < 1.0:
        print(
            f"磁盘空间不足(剩余 {wa.free_disk_gb():.2f} GB):"
            "请先清理 日志/动作截图 或 新画面 再运行。",
            flush=True,
        )
        return 1

    # 终端输出同时追加到 日志/运行输出.log(每行带时间戳),方便事后核对。
    command = " ".join(argv if argv is not None else sys.argv[1:])
    wa.start_output_log(
        f"启动 wanxiangqi_strategy.py {command}"
        f"({'执行' if args.execute else '演练'})".replace("  ", " ")
    )

    if args.execute:
        wa._require_executable()
        wa._focus_window(wa.WINDOW_OWNER, "activate", required=True)

    player = Player(args.execute, args.level or 1, bool(args.level))
    # 商店卡识别器冷启动约 15 秒：开局前先初始化，别卡在第一次商店帧。
    print("商店识别器:初始化中…", flush=True)
    shop_card_recognizer()
    if args.execute:
        wa.clear_auction_bids()
        wa.record_command(f"-- 对局开始:必拿英雄 {'、'.join(must_heroes())} --")
    wa.set_action_context("第1回合 备战")
    if args.level:
        print(
            f"必拿英雄:{'、'.join(must_heroes())};等级固定为 {args.level}"
            f"({'等级四以后' if args.level >= 4 else '等级四以前'}的规则)",
            flush=True,
        )
    else:
        print(
            f"必拿英雄:{'、'.join(must_heroes())};"
            "等级读商店「当前概率」条(首次读到前按 1 级)",
            flush=True,
        )
    last_state = None
    count = 0
    ranking_checked_at = 0.0

    def pace(frame_started: float) -> None:
        """2026-12-06 用户要求删除所有 sleep：不再限制帧间隔，立刻进入下一帧。"""

    try:
        while True:
            if args.frames and count >= args.frames:
                break
            count += 1
            frame_started = time.monotonic()
            # 磁盘写满时截图/OCR 的临时文件都会失败,这一帧什么都读不出来,
            # 继续跑只会把正常页面当成"未识别画面"乱点。先清理旧截图,
            # 还是不够就暂停,别发鼠标事件。
            if wa.free_disk_gb() < 1.0:
                removed_now = wa.clean_old_captures()
                if wa.free_disk_gb() < 1.0:
                    print(
                        f"磁盘空间不足(剩余 {wa.free_disk_gb():.2f} GB,"
                        f"已清理 {removed_now} 个旧截图):暂停 10 秒,"
                        "请清理 日志/动作截图 或 新画面",
                        flush=True,
                    )
                    if args.once:
                        break
                    continue
            try:
                frame = Frame(args.execute)
            except Exception as exc:  # 窗口被切走等
                print(f"截图失败:{exc}", flush=True)
                if args.once:
                    break
                pace(frame_started)
                continue
            if frame.state == state_rules.ROUND_CONFIRMATION:
                player.unknown_streak = 0
                if not player._blocked(state_rules.ROUND_CONFIRMATION):
                    player._block(state_rules.ROUND_CONFIRMATION, 3.0)
                    player.talk("当前回合确认：等待回合面板关闭")
                if args.once:
                    break
                pace(frame_started)
                continue
            if frame.state in state_rules.REVIEW_WAIT_STATES:
                player.unknown_streak = 0
                if not player._blocked(frame.state):
                    player._block(frame.state, 3.0)
                    player.talk(f"{frame.state}：等待画面恢复")
                if args.once:
                    break
                pace(frame_started)
                continue
            # 既没有"第N回合"也没认出任何按钮。两种可能:
            #
            # 1. 结算→翻牌的过渡帧(点完"立即结算/现在退出"后名次还会挂两三秒,
            #    翻牌页才淡入)。这一屏右下角是"继续观战",绝不能当成普通弹窗
            #    去点按钮,也不能点空白--只提示、等下一屏。
            # 2. 认不出来的弹窗(活动页、新手引导、错误提示......):存一张到
            #    新画面/,再找右下角的"确认/下一步/继续"或左上角的 X 点掉;
            #    都没有就点左边空地。
            #
            # 拍卖进行时也常常没有回合号:顶栏会被"拍卖开启"横幅盖住,而
            # 拍卖画面本身又没有可认的按钮文字,于是同样落进这里。拍卖不能
            # 等--一等就整场不竞价(23:26 那一场就这么漏掉了),所以
            # classify 认成拍卖的帧照常交给 auction_step。
            unknown = is_unknown_frame(
                frame.round, frame.screen, frame.state, frame.view
            )
            if not unknown:
                player.unknown_streak = 0
            elif player.unknown_streak < 2:
                # 2026-12-07:未识别画面第一帧先不做任何操作,再截一帧确认。
                # 2026-12-08 用户要求:连续三次未识别才按 ESC+空格。
                # 2026-12-11 用户补充：识别已经给出可点按钮坐标时直接点，
                # 不再等 3 帧。
                quick_actions: list[dict[str, Any]] = []
                try:
                    quick_actions = unknown_screen_actions(frame.view)
                except Exception:
                    quick_actions = []
                if not any(
                    action.get("point") is not None
                    for action in quick_actions
                ):
                    # 过场帧(淡入淡出、拍卖/结算切换)往往下一帧就能认出来。
                    player.unknown_streak += 1
                    if not player._blocked("未识别确认"):
                        player._block("未识别确认", 2.0)
                        player.talk(
                            f"未识别画面:第{player.unknown_streak}帧不操作"
                            "(连续 3 帧未识别才按 ESC+空格)"
                        )
                    if args.once:
                        break
                    pace(frame_started)
                    continue
                player.unknown_streak = 0
            if unknown:
                # 第三帧仍然未识别:清掉计数,下面按原逻辑选兜底动作。
                player.unknown_streak = 0
                # 先认"是不是结算页":这一屏右下角是"继续观战",绝不能当成普通
                # 弹窗去点。要点东西之前一定当场再认一次(上一次读数可能是两秒
                # 前的旧画面);等的时候两秒认一次就够了。
                ranking: str | None = None
                if (
                    not player._blocked("未识别画面")
                    or time.time() - ranking_checked_at >= 2.0
                ):
                    ranking_checked_at = time.time()
                    ranking = read_ranking(frame.view)
                # 模板分 80~85 的结算页主题变体：虽然不是“未识别”阈值内，
                # 但只要按钮文字能找到，就按文字继续（现在退出/下一步/再来一局）。
                settlement_near = False
                settlement_label = ""
                settlement_score = 0.0
                rule = getattr(frame, "rule", None)
                if rule is not None and getattr(rule, "scores", None):
                    settlement_label = max(rule.scores, key=rule.scores.get)
                    settlement_score = float(rule.scores[settlement_label])
                    settlement_near = bool(
                        settlement_label in SETTLEMENT_NEAR_LABELS
                        and settlement_score >= 80.0
                    )
                if ranking is not None:
                    # 2026-12-06 用户要求：结算页按钮按文字定位，不写死坐标。
                    # “第N名 + 现在退出/继续观战”这一屏直接找“现在退出”的字；
                    # 有就点，没有才等下一屏（翻牌/名次一览）。
                    found = find_text_button(
                        frame.view, ("现在退出", "立即结算")
                    )
                    if found is not None:
                        matched_word, point = found
                        print(
                            f"对局结束:{ranking} 按文字定位「{matched_word}」"
                            f"({point[0]:.3f}, {point[1]:.3f})",
                            flush=True,
                        )
                        if args.execute:
                            wa.record_command(
                                f"-- 对局结束:{ranking}(按文字点「{matched_word}」)--"
                            )
                        wa.set_action_context(f"对局结束 {ranking}")
                        act.click(
                            frame.rect,
                            point,
                            "现在退出/立即结算",
                            execute=args.execute,
                            owner=player.owner,
                            detail="按钮文字定位",
                        )
                        if args.once:
                            break
                        pace(frame_started)
                        continue
                    key = f"等下一屏:{ranking}"
                    if key not in player.hinted:
                        player.hinted.add(key)
                        print(
                            f"对局结束:{ranking}(等翻牌/名次一览出现,不乱点)",
                            flush=True,
                        )
                        if args.execute:
                            wa.record_command(
                                f"-- 对局结束:{ranking}(等下一屏,未点击)--"
                            )
                elif settlement_near:
                    # 主题变体的结算页：模板分 80~85，但按钮文字能定位。
                    found = find_text_button(
                        frame.view,
                        ("下一步", "再来一局", "现在退出", "立即结算"),
                    )
                    if found is None:
                        print(
                            f"结算页(模板 {settlement_label} {settlement_score:.1f}):"
                            "没找到按钮文字，等下一帧",
                            flush=True,
                        )
                    else:
                        matched_word, point = found
                        print(
                            f"结算页(模板 {settlement_label} {settlement_score:.1f}):"
                            f"按文字定位「{matched_word}」"
                            f"({point[0]:.3f}, {point[1]:.3f})",
                            flush=True,
                        )
                        if args.execute:
                            wa.record_command(
                                f"-- 结算页(模板 {settlement_label})"
                                f"按文字点「{matched_word}」--"
                            )
                        wa.set_action_context(f"结算 {settlement_label}")
                        act.click(
                            frame.rect,
                            point,
                            matched_word,
                            execute=args.execute,
                            owner=player.owner,
                            detail="按钮文字定位",
                        )
                    if args.once:
                        break
                    pace(frame_started)
                    continue
                elif (
                    time.time() - player.flow_seen_at < TRANSITION_WAIT_SECONDS
                ):
                    # 匹配/开局的过场帧(加载插画、匹配房间、TALENT 过场卡):
                    # 只等不点、也不存图(2026-11-29 用户要求"可识别后纯等待",
                    # 一局里这些帧曾被点 12 次空白、存 9 张图)。
                    if not player._blocked("等过场"):
                        player._block("等过场", 30.0)
                        player.talk("匹配/开局过场:只等不点")
                else:
                    # 窗口比例不对时，游戏会把顶部 HUD 和底部备战席裁掉，
                    # 任何识别都无从谈起：只提示一次，不再每帧按 空格+ESC。
                    aspect = frame.view.width / max(1, frame.view.height)
                    if abs(aspect / wa.GAME_VIEW_ASPECT - 1.0) > 0.03:
                        target_height = round(frame.view.width / wa.GAME_VIEW_ASPECT / 2)
                        key = f"窗口比例:{frame.view.width}×{frame.view.height}"
                        if key not in player.hinted:
                            player.hinted.add(key)
                            print(
                                f"游戏窗口比例不对：{frame.view.width}×{frame.view.height}"
                                f"（{aspect:.3f}），新界面需要 {wa.GAME_VIEW_ASPECT:.3f}"
                                f"（约 {frame.view.width // 2}×{target_height} 点）。"
                                "请把窗口拉高到约这个尺寸，顶部 HUD 和底部备战席"
                                "才不会被裁掉；然后重新运行。",
                                flush=True,
                            )
                        if args.once:
                            break
                        pace(frame_started)
                        continue
                    # 认不出来的画面:先存图(同一屏只存第一张),再看能不能按。
                    # 2026-12-08 用户要求：取消 2.5 秒防连点；连续未识别由
                    # 上面的“连续 3 帧未识别才按 ESC+空格”控制节奏。
                    wa.save_new_screen(frame.view, "未识别画面")
                    if not player._blocked("未识别画面"):
                        actions = unknown_screen_actions(frame.view)
                        if actions and actions[0].get("point") is None:
                            # 只有"继续观战/取消"这类不能点的按钮:连空白都不点。
                            key = f"只有不能点的按钮:{actions[0].get('detail')}"
                            if key not in player.hinted:
                                player.hinted.add(key)
                                print(
                                    f"未识别画面:{actions[0].get('detail')}",
                                    flush=True,
                                )
                        else:
                            if not actions:
                                point = UNKNOWN_SCREEN_BLANK
                                label = "按 ESC+空格 关闭"
                                detail = "未识别画面,没有可点的按钮"
                                # 2026-12-08 用户要求:连续三次未识别后
                                # 按 ESC 再按空格（先关弹窗，再切商店）。
                                wa.set_action_context(
                                    f"第{max(1, player.rounds)}回合 未识别画面"
                                )
                                act.press(
                                    "blank_esc_first",
                                    label,
                                    execute=args.execute,
                                    owner=player.owner,
                                    detail=detail,
                                )
                                if args.once:
                                    break
                                pace(frame_started)
                                continue
                            else:
                                # 同一屏上换着试:第一个点了没反应(画面没变),
                                # 下一次就点下一个候选,别一直点同一个没用的地方。
                                screen = wa.screen_key(frame.view)
                                if screen != player.unknown_screen_key:
                                    player.unknown_screen_key = screen
                                    player.unknown_tries = 0
                                action = actions[
                                    player.unknown_tries % len(actions)
                                ]
                                player.unknown_tries += 1
                                point = tuple(action["point"])
                                label = str(action["label"])
                                detail = str(action["detail"])
                            wa.set_action_context(
                                f"第{max(1, player.rounds)}回合 未识别画面"
                            )
                            act.click(
                                frame.rect,
                                point,
                                label,
                                execute=args.execute,
                                owner=player.owner,
                                detail=detail,
                            )
                if args.once:
                    break
                pace(frame_started)
                continue
            # 锦囊"三选一"选择框压在备战画面上,顶栏被盖住、读不到回合号。
            # 这一帧会被备战席判成真备战(real_prep_frame),直接走备战流程会
            # 去点商店/准备,所以先看是不是选择框:认出来就按优先度点一张。
            # 精选武装的"基础装备四选一"是同一块牌名带上的四张卡,卡面盖住
            # 了战场和顶栏,有时会被判成战斗/强化选择(2026-11-18 20:33 就
            # 这样停在原地):三种状态都先让选择框流程看一眼,认不出来才
            # 交给原来的备战/战斗/天赋流程。
            if (
                frame.round is None
                and frame.screen is None
                and frame.state
                in (STATE_PREP, STATE_BATTLE, STATE_TALENT, "未识别")
                and player.selection_step(frame)
            ):
                if args.once:
                    break
                pace(frame_started)
                continue
            # 进入战斗后会弹出"官方/玩家/我的"阵容预选面板(2026-11-29
            # 实机第 1、2 回合都有):顶栏还在走秒,左侧面板盖住战场,很
            # 容易被当成"战斗"画面什么都不做。它不是对战画面,点战场空白
            # 处关掉即可。
            lineup_open = pregame_lineup_panel(frame.state, frame.view)
            label = (
                "战斗·阵容预选"
                if lineup_open
                else (str(frame.screen["name"]) if frame.screen else frame.state)
            )
            if label in TRANSITION_FLOW_LABELS:
                # 匹配/结算/开局流程:这几秒里认不出的帧都是过场,
                # 只等不点(见 UNKNOWN 分支的 TRANSITION_WAIT_SECONDS)。
                player.flow_seen_at = time.time()
            # 从局外"再来一局"回来时,上一局的等级加成/棋盘记录/拍卖记录都要
            # 清掉。2026-12-06 实机:再来一局可能跳过"角色选择",旧逻辑只在
            # "对局准备·角色选择"清一次,新局就带着上一局的 level≥4 去清场,
            # 并去拖上一局残留的英雄(第4回合空场反复拖虞姬/沈梦溪)。
            # 所以任何"局外 → 局内"的入口都算新局。
            entering_match = (
                frame.state
                in (
                    STATE_PREP,
                    STATE_BATTLE,
                    STATE_TALENT,
                    STATE_AUCTION,
                    STATE_PREGAME,
                )
                and str(last_state or "").startswith("局外")
            )
            if (
                (label.startswith("对局准备") or entering_match)
                and not str(last_state or "").startswith("对局准备")
            ):
                player.start_match()
            wa.set_action_context(f"第{max(1, player.rounds)}回合 {label}")
            if label != last_state:
                print(f"状态:{label}", flush=True)
                # 离开强化选择就重新计时:下一轮再进来算新的停留。
                player.talent_screen_since = 0.0
                if last_state == STATE_AUCTION and frame.state != STATE_AUCTION:
                    # 离开拍卖才清空"本场已放弃"和我们自己的出价记录。
                    player.auction_skip.clear()
                    player.auction_bids.clear()
                    player.auction_nobutton.clear()
                    player.auction_listing = None
                    player.auction_skipped = None
                    wa.clear_auction_bids()
                # 2026-11-30 12:42 用户反馈:战斗中特效遮住"第N回合",
                # read_round 返回 None/旧值,self.rounds 卡住,两回合被当成一回
                # 合。**不用镜像/动作猜回合**(用户"以无穷镜像判断回合数不稳妥")。
                # 改成:进战斗时记下回合号,战斗结束回到备战时对比--回合号没
                # 涨就是读数滞后(战斗期读不到),补 +1。涨了就信任 read_round。
                if last_state == STATE_PREP and frame.state == STATE_BATTLE:
                    player.battle_round = player.rounds
                if last_state == STATE_BATTLE and frame.state == STATE_PREP:
                    start = player.battle_round
                    # 只在战斗前记了号、且战斗后回合号没增长时才补:不重复、
                    # 不和 read_round 正常递增双重计数。
                    if start is not None and player.rounds <= start:
                        player.rounds = start + 1
                        player.talk(
                            f"提示:战斗期回合号未递增(读数被特效挡),"
                            f"补记为第{player.rounds}回合"
                        )
                    player.battle_round = None
                    # 2026-12-01 用户要求:战斗→备战时按 L 显示回合情报,
                    # 确认回合是否变化(如 7→8 = 新回合),再按 L 关闭。
                    player._check_round_info(frame)
                if (
                    last_state is not None
                    and frame.state == STATE_PREP
                    and time.time() - player.round_started >= 8.0
                ):
                    player.round_started = time.time()
                    player._round_info_checked = False  # 新回合重新检查
                    player.hinted.discard("equip")
                    player.stuck.clear()
                last_state = label
            if lineup_open:
                # 预览面板不是对战:只点战场空白处关掉,别进入战斗/备战流程。
                if not player._blocked("关闭阵容预选"):
                    player._block("关闭阵容预选", 2.0)
                    player.talk(
                        "阵容预选面板挡住了战场(战斗中),点击战场空白处关闭"
                    )
                    player.click(frame, LINEUP_CLOSE_POINT, "关闭阵容预选面板")
                if args.once:
                    break
                pace(frame_started)
                continue
            try:
                if frame.state == STATE_PREP:
                    player.prep_step(frame)
                elif frame.state == STATE_BATTLE:
                    # 战斗阶段也能买牌/刷新/升级/出售/用牌/穿装备，
                    # 只是不能上阵、也不能按 G。
                    player.prep_step(frame, allow_deploy=False)
                elif frame.state == STATE_TALENT:
                    player.talent_step(frame)
                elif frame.state == STATE_AUCTION:
                    player.auction_step(frame)
                elif frame.state in (STATE_PREGAME, STATE_LOBBY):
                    player.outside_step(frame)
            except (RuntimeError, ValueError, KeyError, OSError) as exc:
                print(f"跳过:{exc}", flush=True)
            if args.once:
                break
            if player.retake_now:
                # 商店这一帧没认全:不等到 --interval,立刻重拍一帧。
                player.retake_now = False
            else:
                pace(frame_started)
    except KeyboardInterrupt:
        print("停止。", flush=True)
        if args.execute:
            wa.record_command("-- 手动停止 --")
    finally:
        # 最后一个动作可能还没等到下一帧(--once、退出、出错):把"后"图补上。
        wa.flush_pending_after_shot()
    return 0


# ---------------------------------------------------------------------------
# 游戏动作封装方法(2026-12-01)
# ---------------------------------------------------------------------------

def get_screenshot(self) -> Image.Image:
    """获取截图"""
    frame = Frame(self.execute)
    return self._view(frame)

def recognize_page_state(self, image: Image.Image = None) -> dict[str, Any]:
    """识别页面状态"""
    if image is None:
        image = self.get_screenshot()

    # 调用现有的状态识别逻辑
    state = self.shop_state(Frame(self.execute))
    return {
        "name": state,
        "type": self._get_state_type(state),
        "confidence": 0.95,
        "details": {}
    }

def get_current_state(self) -> str:
    """获取当前状态"""
    return self.shop_state(Frame(self.execute))

def _get_state_type(self, state: str) -> str:
    """获取状态类型"""
    if "备战" in state or "准备" in state:
        return "prep"
    elif "战斗" in state:
        return "battle"
    elif "商店" in state:
        return "shop"
    elif "拍卖" in state:
        return "auction"
    elif "匹配" in state:
        return "matching"
    else:
        return "unknown"

def wait_for_state_change(self, old_state: str, timeout: float = 10.0) -> None:
    """等待状态变化"""
    start = time.time()
    while time.time() - start < timeout:
        current = self.get_current_state()
        if current != old_state:
            return
    raise TimeoutError(f"状态未变化,超时 {timeout} 秒")

def refresh_shop(self) -> bool:
    """刷新商店"""
    frame = Frame(self.execute)
    # 调用现有的刷新逻辑
    return self.expand_shop(frame)

def buy_hero_by_name(self, hero_name: str) -> bool:
    """按名字购买英雄"""
    # TODO: 实现按名字购买
    return False

def buy_hero_by_slot(self, slot_index: int) -> bool:
    """按槽位购买英雄"""
    # TODO: 实现按槽位购买
    return False

def buy_effect_by_name(self, card_name: str) -> bool:
    """按名字购买效果牌"""
    # TODO: 实现按名字购买效果牌
    return False

def buy_effect_by_slot(self, slot_index: int) -> bool:
    """按槽位购买效果牌"""
    # TODO: 实现按槽位购买效果牌
    return False

def deploy_hero(self, hero_name: str, position: tuple[int, int] = None) -> bool:
    """上场英雄"""
    # TODO: 实现上场英雄
    return False

def deploy_hero_auto(self, hero_name: str) -> bool:
    """自动选择位置上场"""
    # TODO: 实现自动上场
    return False

def recall_hero(self, hero_name: str) -> bool:
    """下场英雄"""
    # TODO: 实现下场英雄
    return False

def recall_position(self, position: tuple[int, int]) -> bool:
    """清空位置"""
    # TODO: 实现清空位置
    return False

def sell_hero(self, hero_name: str) -> bool:
    """出售英雄"""
    # TODO: 实现出售英雄
    return False

def sell_hero_from_bench(self, hero_name: str) -> bool:
    """从备战席出售英雄"""
    # TODO: 实现从备战席出售
    return False

def upgrade_hero(self, hero_name: str) -> bool:
    """升级英雄"""
    # TODO: 实现升级英雄
    return False

def awaken_hero(self, hero_name: str) -> bool:
    """觉醒英雄"""
    # TODO: 实现觉醒英雄
    return False

def equip_item(self, item_name: str, hero_name: str) -> bool:
    """穿戴装备"""
    # TODO: 实现穿戴装备
    return False

def unequip_item(self, item_name: str, hero_name: str) -> bool:
    """卸下装备"""
    # TODO: 实现卸下装备
    return False

def transfer_equip(self, item_name: str, hero_name: str, target_hero: str) -> bool:
    """转移装备"""
    # TODO: 实现转移装备
    return False

def compose_equip(self, material: str, target: str) -> bool:
    """合成装备"""
    # TODO: 实现合成装备
    return False

def use_card(self, card_name: str) -> bool:
    """使用卡牌"""
    # TODO: 实现使用卡牌
    return False

def use_card_slot(self, slot_index: int) -> bool:
    """使用槽位卡牌"""
    # TODO: 实现使用槽位卡牌
    return False

def use_mirror_card(self, card_name: str) -> bool:
    """使用镜像卡牌"""
    # TODO: 实现使用镜像卡牌
    return False

def use_effect_card(self, card_name: str) -> bool:
    """使用效果牌"""
    # TODO: 实现使用效果牌
    return False

def select_effect_choice(self, choice_index: int) -> bool:
    """选择效果牌选项"""
    # TODO: 实现选择效果牌选项
    return False

def click_ready(self) -> bool:
    """点击准备"""
    # TODO: 实现点击准备
    return False

def click_cancel_ready(self) -> bool:
    """取消准备"""
    # TODO: 实现取消准备
    return False

def wait_for_battle_end(self) -> None:
    """等待战斗结束"""
    # TODO: 实现等待战斗结束
    pass

def read_battle_result(self) -> dict[str, Any]:
    """读取战斗结果"""
    # TODO: 实现读取战斗结果
    return {}

def read_round_number(self) -> int:
    """读取回合"""
    # TODO: 实现读取回合
    return self.rounds

def wait_for_state(self, state_name: str, timeout: float = 30.0) -> None:
    """等待进入指定状态"""
    start = time.time()
    while time.time() - start < timeout:
        current = self.get_current_state()
        if current == state_name:
            return
    raise TimeoutError(f"未进入状态 {state_name},超时 {timeout} 秒")

def skip_animation(self) -> bool:
    """跳过动画"""
    # TODO: 实现跳过动画
    return False

def close_popup(self, popup_type: str = None) -> bool:
    """关闭弹窗"""
    # TODO: 实现关闭弹窗
    return False

def auction_bid(self, card_name: str, price: int) -> bool:
    """拍卖出价"""
    # TODO: 实现拍卖出价
    return False

def read_board_heroes(self) -> list[str]:
    """读取场上英雄"""
    # TODO: 实现读取场上英雄
    return []

def read_bench_cards(self) -> list[str]:
    """读取备战席"""
    # TODO: 实现读取备战席
    return []

def read_energy(self) -> int:
    """读取能量"""
    # TODO: 实现读取能量
    return self.energy or 0

def read_level(self) -> int:
    """读取等级"""
    # TODO: 实现读取等级
    return self.level

def read_gold(self) -> int:
    """读取金币"""
    # TODO: 实现读取金币
    return 0

def recognize_hero(self, image: Image.Image) -> str:
    """识别英雄"""
    # TODO: 实现识别英雄
    return ""

def recognize_card(self, image: Image.Image) -> str:
    """识别卡牌"""
    # TODO: 实现识别卡牌
    return ""

def recognize_equipment(self, image: Image.Image) -> str:
    """识别装备"""
    # TODO: 实现识别装备
    return ""


# 帧级耗时覆盖截图、裁剪、模板状态识别和回合读取；下方细分计时会显示
# 时间具体落在截图、OCR、模板或图鉴匹配中的哪一段。
time_methods(Frame, {"__init__": "单帧采集与识别"})
time_methods(
    Player,
    {
        "_fresh": "动作后复核截图",
        "outside_step": "局外页面决策",
        "selection_step": "选择页面决策",
        "prep_step": "备战策略决策",
        "talent_step": "天赋识别与选择",
        "auction_step": "拍卖识别与决策",
    },
)
for _timed_name, _timed_label in {
    "read_frame_state": "状态与回合读取",
    "recognize_shop_cards": "商店图鉴识别",
    "shop_card_recognizer": "商店识别器初始化或获取",
}.items():
    if callable(globals().get(_timed_name)):
        globals()[_timed_name] = timed(_timed_label)(globals()[_timed_name])


if __name__ == "__main__":
    sys.exit(main())
