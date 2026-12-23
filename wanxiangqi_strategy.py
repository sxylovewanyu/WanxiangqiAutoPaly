#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按"策略/"里的规则自动打一局王者万象棋(默认只演练,加 --execute 才操作)。

画面状态识别(在 画面当前状态确认/ 的训练帧上验证):

    拍卖       右下按钮区饱和度 S < 120,且画面有拍卖的正面证据
                (顶栏"拍卖开启/预览/等待其他玩家战斗结束/出价"、白色选卡框、
                 顶部 4~6 张待拍卡,或准备相位的三角台座)
    强化选择   中部三卡区近黑(V<30)占比 >= 0.28(升级后的天赋三选一同版式)
    战斗       右上伤害统计面板可直接确认
    备战       已确认备战控件；证据不足时等待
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
    3. 备战席的锦囊牌(性质见 S2 卡牌使用条件.json):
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
       最多拖 3 个候选位置;拖完由下一帧顺路核对棋盘人数,5 秒没上成就
       不重新扫描棋盘、直接尝试下一个位置,三处都失败则本回合跳过。拖前不再
       截帧做"第二帧复现"复核(B4:同步复核一只要多花约 1 秒,改由拖后
       顺路核对+次数封顶兜住)
    不论等级,备战席上非必拿英雄都会卖掉(弈星不卖):席满之后新牌会掉进
    右边"开战后删除"的溢出格,必拿英雄买进来也会被顶掉。
       带"登场/退场"词条的非必拿英雄(表里的 tags)要先上阵再卖:这一帧
       拖上场触发登场,下一帧从场上向下拖到出售区,卖出时触发退场;没有
       这两个词条的照旧直接从备战席向下拖去出售区。只出售英雄卡。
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
import os
import random
import re
import importlib.util
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from functools import wraps, lru_cache

from wanxiangqi_shop_back import looks_like_card_back as _looks_like_card_back
from wanxiangqi_shop_visual import is_shop_fei, shop_yao_score
import wanxiangqi_timing as timing
from wanxiangqi_timing import log_timing, timed, time_methods
from pathlib import Path
from typing import Any

from wanxiangqi_env import ensure_dependencies

ensure_dependencies()

import cv2
import math
import numpy as np
from PIL import Image, ImageOps

import wanxiangqi_action_api as act
from wanxiangqi import login
from wanxiangqi.geometry import region_center
import wanxiangqi_actions as wa
from types import SimpleNamespace
import wanxiangqi_frame_guard as frame_guard
import wanxiangqi_action_regions as action_regions
from wanxiangqi import s2_catalog
import wanxiangqi_art as art
import wanxiangqi_state_rules as state_rules
import wanxiangqi_scene_bridge as scene_bridge
import wanxiangqi_lineups as lineups
from wanxiangqi import ali_strategy as ali
from wanxiangqi import ali_observation
from wanxiangqi_live_ui import live_foreground, protection_cancel_point
from wanxiangqi_action_api import find_text_button

from wanxiangqi.config import read_json, region_at
from wanxiangqi.paths import BOARD_STATE_PATH, ROOT
from wanxiangqi.shop import (
    ODDS_ZERO_LOOKALIKES, SHOP_ODDS_BAND, SHOP_ODDS_COLUMNS, SHOP_ODDS_TABLE,
    _odds_percent, _parse_vertical_odds, free_refresh_count, level_for_round,
    parse_shop_odds, refresh_button_state,
)
from wanxiangqi.text import normalize

MUST_PATH = ROOT / "策略" / "必拿英雄.json"
EXTRA_PATH = ROOT / "策略" / "额外上阵.json"
FIXED_POSITION_PATH = ROOT / "策略" / "固定站位"
DEPLOY_CANDIDATES_PATH = ROOT / "策略" / "上阵候选位置.json"
EFFECT_NATURE_PATH = ROOT / "图鉴" / "牌面专项_S2_2.0.1.2" / "卡牌使用条件.json"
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
from wanxiangqi_special_cards import YAO_DEER_HAND, exact as special_card_exact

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
    if lineups.ali_mode:
        plan = ali.load_formation()
        cells = plan["站位"][plan["默认方案"]]
        roster = lineups.roster()
        positions = {n: ",".join(map(str, cells[ali.name(n)])) for n in roster}
        return {**{f"No{i}": n for i, n in enumerate(roster, 1)}, "位置": positions}
    roster = lineups.roster()
    if roster:
        return {**{f"No{i}": name for i, name in enumerate(roster, 1)},
                "位置": lineups.configuration()["位置"]}
    return read_json(MUST_PATH)


def must_heroes() -> list[str]:
    """策略/必拿英雄.json 里的英雄名(按 No1 → No4)。"""
    data = _must_data()
    keys = sorted((key for key in data if re.fullmatch(r"No\d+", key)), key=lambda key: int(key[2:]))
    ordered = [data[key] for key in keys if isinstance(data.get(key), str) and data[key].strip()]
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
    alternatives = (
        configured[1:]
        if preferred is not None and configured and configured[0] != preferred
        else configured
    )
    for cell in ([primary] if primary else []) + alternatives:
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
    if lineups.ali_mode:
        return {}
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
    positions = {
        str(entry["name"]): tuple(entry["cell"])
        for entry in fixed_hero_entries()
        if entry.get("cell")
    }
    positions.update(deploy_cells())
    return positions


def fixed_priority() -> list[str]:
    """固定站位表的序号顺序(没有这份表时为空)。"""
    return [str(entry["name"]) for entry in fixed_hero_entries()]


def fixed_tags(hero: str) -> tuple[str, ...]:
    """词条始终从 S2 正式牌文提取；固定站位只保留用户顺序和位置。"""
    return s2_catalog.hero_tags(hero)


def effect_target_tags(hero: str) -> tuple[str, ...]:
    """S2 没有普通武则天，旧目录短名只作真假女帝别名。"""
    # S2 原始卡 1011361（关联卡牌索引），实机 2026-12-23 00:47:42
    # 只有古币联动效果，00:56:54 唤醒被拒绝。历史普通五阶卡词条不可带入。
    if ali.name(hero) == ali.ENGINE:
        return ()
    return fixed_tags(hero)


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
    return any(tag in effect_target_tags(hero) for tag in SALE_AFTER_DEPLOY_TAGS)


@lru_cache(maxsize=1)
def effect_natures() -> dict[str, dict[str, Any]]:
    """S2 2.0.1.2 图鉴是唯一普通效果牌使用规则源；旧版性质表不再读取。"""
    data = read_json(EFFECT_NATURE_PATH)
    if data.get("patch") != "2.0.1.2":
        raise ValueError("效果牌规则版本不是 S2 2.0.1.2")
    rules = {}
    for card in data["cards"]:
        if card.get("kind") != "effect" or card.get("target_mode") not in ("none", "specified"):
            continue
        name = card["name"]
        mode = card["target_mode"]
        choice = card.get("post_use_choice")
        rule = {"名称": name, "性质": "指定目标" if mode == "specified" else "二次选择" if choice else "立即生效",
                "依据": card["source_url"], "目标类型": card.get("target_kind"),
                "目标数量": card.get("target_count", 0), "S2": card}
        if mode == "specified":
            spec = {}
            for condition in card.get("target_filters", []):
                field, value = condition["field"], condition["value"]
                if field in ("faction", "tier", "hero_level", "keyword", "awakened"):
                    spec[{"faction": "阵营", "tier": "品阶", "hero_level": "最低等级",
                          "keyword": "词条", "awakened": "已觉醒"}[field]] = value
                elif field == "zone" and value == "battlefield":
                    spec["场上"] = True
                elif field not in ("eligible_friendly_hero", "legal_summon_cell"):
                    raise ValueError(f"未实现的 S2 目标条件: {name}: {condition}")
            rule["目标"] = spec
        if choice:
            rule["选择"] = {"张数": choice["candidate_count"], "选取": choice["select_count"],
                            "类别": choice["category"]}
        rules[name] = rule
    return rules


EFFECT_POUCH_NAME = re.compile(r"^(?:[0-9０-９]*阶)?效果锦(?:囊)?$")


def effect_rule(name: str) -> dict[str, Any] | None:
    """S2 牌名（含实机锦囊袋）到规则；不回退 S1，不猜未知牌。"""
    cleaned = re.sub(r"\s+", "", str(name or ""))
    if not cleaned:
        return None
    natures = effect_natures()
    if cleaned in natures:
        return natures[cleaned]
    key = normalize(cleaned)
    matches = [rule for card_name, rule in natures.items() if normalize(card_name) == key]
    if len(matches) == 1:
        return matches[0]
    if EFFECT_POUCH_NAME.fullmatch(cleaned):
        return {"名称": cleaned, "性质": "二次选择", "目标类型": None,
                "选择": {"张数": None, "选取": 1, "类别": "效果牌"}}
    return None


def effect_picks(name: str) -> int:
    return int(((effect_rule(name) or {}).get("选择") or {}).get("选取") or 0)


def effect_needs_target(name: str) -> bool:
    return (effect_rule(name) or {}).get("性质") == "指定目标"


def effect_required_tag(rule: dict[str, Any] | None) -> str | None:
    return ((rule or {}).get("目标") or {}).get("词条")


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
                best = (area, bx, by, bw, bh, px, py, pw, ph)
            break
    if best is None:
        return None
    _area, bx, by, bw, bh, px, py, pw, ph = best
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
    bbox = ((left+px)/width,(top+py)/height,(left+px+pw)/width,(top+py+ph)/height)
    return features,frame_guard.LocatedPoint(centre,bbox)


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


def _ready_outline(view,point):
    """Locate a full capsule around a recognized label; glyph-only crops cannot click."""
    width,height=view.size
    x,y=point
    left,top,right,bottom=frame_guard.pixel_box(view.size,
        (max(0,x-.13),max(0,y-.08),min(1,x+.085),min(1,y+.08)))
    gray=np.asarray(view.crop((left,top,right,bottom)).convert("L"))
    canny=cv2.Canny(gray,20,65)
    contours,_=cv2.findContours(canny,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    xx,yy=x*width-left,y*height-top
    found=[]
    for contour in contours:
        l,t,w,h=cv2.boundingRect(contour)
        if not (l>0 and t>0 and l+w<right-left and t+h<bottom-top
                and .035*height<=h<=.095*height and .017*width<=w<=.15*width
                and .49<=w/h<=4.3 and l<xx<l+w and t<yy<t+h
                and abs(yy-t-h/2)<h*.32 and abs(xx-l-w/2)<w*.46
                and cv2.contourArea(contour)>=.62*w*h):
            continue
        found.append(((left+l)/width,(top+t)/height,(left+l+w)/width,(top+t+h)/height))
    bbox=max(found,key=lambda b:(b[2]-b[0])*(b[3]-b[1]),default=None)
    if bbox is None:
        bbox=action_regions.text_control_bbox(view,point)
    return frame_guard.LocatedPoint(point,bbox)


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
            control = centre if filename=="准备就绪1.png" else _ready_outline(view,centre)
            if control.bbox is not None:
                return label,control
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
            control=_ready_outline(view,centre)
            if control.bbox is not None:
                return label,control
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
        point = (centre_x / width, centre_y / height)
        control=_ready_outline(view,point)
        if control.bbox is not None:
            return label,control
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
    return any("概率" in normalize(text)
               for text, _, _ in _shop_odds_readings(view, SHOP_ODDS_PANEL_NARROW))


def _shop_odds_readings(view, band):
    """阶段检测和等级解析共用概率栏的 OCR，包括读空的结果。"""
    cache = getattr(view, "_wxq_odds_readings", None)
    if cache is None:
        cache = view._wxq_odds_readings = {}
    if band not in cache:
        x, y, w, h = band
        box = (int(view.width*x), int(view.height*y),
               int(view.width*(x+w)), int(view.height*(y+h)))
        cache[band] = wa.read_visible_texts(
            {"odds": view.crop(box)}, cjk_only=False, dedupe=False
        )["odds"]
    return cache[band]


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
    if state_rules.battle_stats_visible(view):
        return STATE_BATTLE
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
            # 备战席只证明仍在棋盘，不证明阶段。
            return STATE_PREP if _prep_button_visible(view) else scene_bridge.BOARD_WAIT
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
    return STATE_PREP if _prep_button_visible(view) else scene_bridge.BOARD_WAIT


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


def _parse_population(text: str) -> tuple[int, int] | None:
    reading = re.fullmatch(r"([0-9])[/／]([1-9])", re.sub(r"\s+", "", text))
    if reading:
        used, capacity = map(int, reading.groups())
        if used <= capacity:
            return used, capacity
    return None


def _population_hud(view: Image.Image) -> tuple[int, int] | None:
    """棋盘右上角己方 N/M。左下角 0/4 属于独立计数，不能用于人口。"""
    w, h = view.size
    if not 1.50 <= w / h < 1.70:
        return None
    def crop(box):
        return view.crop(tuple(round(d) for d in
                         (box[0]*w,box[1]*h,box[2]*w,box[3]*h))).resize((170,68))
    try:
        rows = wa.read_visible_texts({
            "digits": crop((.630,.348,.686,.386)),
            "with_icon": crop((.625,.343,.715,.392)),
        }, cjk_only=False,dedupe=True)
    except Exception:
        return None
    def candidates(readings, icon=False):
        output = set()
        for text,*_ in readings:
            clean = re.sub(r"\s+","",text)
            exact = _parse_population(clean)
            if exact is not None:
                output.add(exact)
                continue
            # 游戏分隔线带装饰，Vision 经常读成 1 / 0；右侧人口图标常读成 2。
            pattern = r"([0-9])[/／10I|:]([1-9])(?:2)?" if icon else r"([0-9])[/／10I|:]([1-9])"
            found = re.fullmatch(pattern,clean)
            if found:
                used,capacity = map(int,found.groups())
                if used <= capacity:
                    output.add((used,capacity))
        return output
    common = candidates(rows["digits"]) & candidates(rows["with_icon"],icon=True)
    return next(iter(common)) if len(common)==1 else None


def frame_population(frame: Frame) -> tuple[int, int] | None:
    if lineups.ali_mode:
        return None
    if not hasattr(frame, "_population"):
        frame._population = _population_hud(frame.view)
    return frame._population


def read_deployed_count(view: Image.Image) -> int | None:
    """棋盘上"已上阵 N/M"里的 N（0~9）；读不到返回 None。

    2026-12-06:空场时地面青绿色光效会被 ``board_heroes`` 误检成血条，
    单靠血条判断"这个英雄还在不在场上"不可靠。棋盘自带的已上阵人数
    是最直接的证据：0 人时棋盘记录一定过期。

    Vision 常把 "0/5" 读成 "015"/"016"（斜杠读成 1），所以取读数里
    第一个数字当人数。
    """
    if lineups.ali_mode:
        return None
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
    observed_population: tuple[int, int] | None = None

    def clear(self) -> None:
        self.heroes.clear()
        self.updated_round = 0
        self.energy = None
        self.shop_locked = None
        self.talents.clear()
        self.detected.clear()
        self.observed_population = None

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
                or required_tag in effect_target_tags(hero.name)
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
        """牌面的"指定英雄"限制;明确要求觉醒时必须有已觉醒记录。"""
        faction = spec.get("阵营")
        if faction and hero.faction != faction:
            return False
        quality = spec.get("品阶")
        # 历史棋盘记录可能仍是旧武则天五阶；S2 别名实际为二阶。
        actual_quality = 2 if ali.name(hero.name) == ali.ENGINE else hero.quality
        if isinstance(quality, int):
            if actual_quality != quality:
                return False
        elif isinstance(quality, (list, tuple)) and len(quality) == 2:
            low, high = int(quality[0]), int(quality[1])
            if not low <= actual_quality <= high:
                return False
        minimum = spec.get("最低等级")
        if isinstance(minimum, int) and hero.level < minimum:
            return False
        if spec.get("已觉醒") is True and hero.awaken != 4:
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
            **({"画面人口": list(self.observed_population)} if self.observed_population else {}),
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
_ROUND_CACHE_LOCK = threading.Lock()
_ROUND_CACHE_MISSING = object()


def read_round(view: Image.Image) -> int | None:
    """顶栏"第N回合"里的回合数;读不到时返回 None。

    顶栏是回合数的**主来源**(2026-11-30 用户确认"顶部数字为主、战斗切换为辅")。
    "第N回合"右侧紧跟倒计时"| 63s",每秒都在变,会把 OCR 注意力抢走。因此用
    **双裁剪互补**(2026-11-30):左 70%(避开倒计时)+ 全宽(有时左 70% 反而把
    "第N回合"本身切掉),任一裁剪读到就用,实测把读不到的帧降到 2/24。
    逐级放大只做兜底。结果按裁剪像素缓存。
    """
    if lineups.ali_mode:
        try:
            from fast_scene import rank_round
            return rank_round(view)[0]
        except (ImportError, ValueError):
            return None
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
        with _ROUND_CACHE_LOCK:
            cached = _ROUND_CACHE.get(key, _ROUND_CACHE_MISSING)
        if cached is _ROUND_CACHE_MISSING:
            cached = _read_round_crop(crop)
            # A background timeout (None) must not populate a shared round cache.
            if cached is not None:
                with _ROUND_CACHE_LOCK:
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


def read_shop_odds(view: Image.Image) -> int | None:
    """商店"当前概率"条对应的棋手等级;商店没展开或读不准时返回 None。

    王者万象棋应用(画面约 1.60)的概率条比 16:9 高:实测 y≈0.50,
    旧的 0.552 带整条裁空,等级永远读不到、四级以后也不刷新商店。
    """
    if view.width / view.height < 1.70:
        readings = _shop_odds_readings(view, SHOP_ODDS_PANEL_NARROW)
        # 标题缺失时，不把折叠背景上的数字误当棋手等级。
        if not any("概率" in normalize(text) for text, _, _ in readings):
            return None
        return _parse_vertical_odds(readings)
    return parse_shop_odds(_shop_odds_readings(view, SHOP_ODDS_BAND))


def read_free_refresh(view: Image.Image, config: dict[str, Any]) -> int:
    """商店右侧刷新按钮上的免费刷新剩余次数;读不到或要花能量时返回 0。"""
    width, height = view.size
    x, y, w, h = region_at(config, "shop", "refresh_button")["xywh"]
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
    normalized = normalize(text)
    if "免费" in normalized or "临时" in normalized:
        digits = wa._first_digit(
            wa.ocr_tasks(
                wa._refresh_count_tasks(view, region_at(config, "shop", "refresh_button"), "refresh")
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
_SHOP_VISIBLE_RIGHT_TRIM: list[tuple[float, tuple[float, ...]]] = []
_SHOP_MAX_ASPECT_DELTA = 0.0025


def _strip_json_comments(text: str) -> str:
    """去掉规则文件里的 // 行注释（裁切规则是 JSONC）。"""
    return re.sub(r"^\s*//.*$", "", text, flags=re.M)


def shop_crop_slots(view_size: tuple[int, int] | None = None) -> list[dict[str, Any]]:
    """商店整卡槽位。传入截图尺寸时返回去掉右侧背景的牌面范围。

    不传尺寸仍返回原识别/购牌复核的标定范围，避免旧模板因裁片横向重采样错位。
    同布局按比例缩放；宽高比超出标定范围时保留原边界。
    """
    global _SHOP_CROP_SLOTS, _SHOP_VISIBLE_RIGHT_TRIM
    if _SHOP_CROP_SLOTS is None:
        try:
            shop = json.loads(
                _strip_json_comments(SHOP_CROP_RULE.read_text("utf-8"))
            )["shop"]
            slots = list(shop["slots"])
            trims = shop.get("visible_right_trim_normalized")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            slots, trims = [], None
        _SHOP_CROP_SLOTS = slots
        _SHOP_VISIBLE_RIGHT_TRIM = []
        for entry in trims if isinstance(trims, list) else []:
            try:
                aspect = float(entry["aspect_ratio"])
                insets = tuple(float(x) for x in entry["insets"])
            except (KeyError, TypeError, ValueError):
                continue
            if 1.0 < aspect < 3.0 and len(insets) == len(slots) and all(0.0 <= x <= .01 for x in insets):
                _SHOP_VISIBLE_RIGHT_TRIM.append((aspect, insets))
    if view_size is None or not _SHOP_VISIBLE_RIGHT_TRIM:
        return _SHOP_CROP_SLOTS
    width, height = view_size
    if width <= 0 or height <= 0:
        return _SHOP_CROP_SLOTS
    aspect = width / height
    sample_aspect, insets = min(_SHOP_VISIBLE_RIGHT_TRIM, key=lambda item: abs(aspect - item[0]))
    if abs(aspect - sample_aspect) > _SHOP_MAX_ASPECT_DELTA:
        return _SHOP_CROP_SLOTS
    out = []
    for slot, inset in zip(_SHOP_CROP_SLOTS, insets):
        # 最后一步才转换为像素，避免逐层取整；保留历史标定下的精确边界。
        trim = round(inset * width)
        if 0 < trim < slot["w"] * width:
            right = round((slot["x"] + slot["w"]) * width) - trim
            slot = dict(slot, w=right / width - slot["x"])
        out.append(slot)
    return out


def shop_card_crops(view: Image.Image) -> list[Image.Image]:
    """用于牌面留图、比对和新模板输入的紧边界裁片，不改旧验证坐标。"""
    return [
        view.crop((
            round(s["x"] * view.width), round(s["y"] * view.height),
            round((s["x"] + s["w"]) * view.width),
            round((s["y"] + s["h"]) * view.height),
        ))
        for s in shop_crop_slots(view.size)
    ]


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
            coords = tuple(slot.get(key) for key in ("x", "y", "w", "h"))
            points[slot_id] = frame_guard.LocatedPoint(
                (float(slot["x"]) + float(slot["w"]) / 2, SHOP_CLICK_Y_NARROW),
                frame_guard.from_xywh(coords),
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
            points[index] = frame_guard.LocatedPoint(
                (float(x) + float(width) / 2, SHOP_CLICK_Y_NARROW),
                frame_guard.from_xywh(slot["xywh"]),
            )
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
        print("商店识别器:初始化完成，SIFT 特征库后台预热", flush=True)
        log_timing(f"耗时[商店识别器初始化]:{time.time() - started:.3f}秒")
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
_SHOP_LIVE_TITLE_ADDITIONS = {
    # Exact names read and manually checked on S2 live shop screenshots.
    # Keep the variant distinct; do not merge it with the ordinary 武则天.
    "金蝉": "英雄", "王昭君": "英雄", "真假女帝·武则天": "英雄",
    "神巫·云中神君": "英雄", "永不失约·百里守约": "英雄", "曜": "英雄",
    "宫本武藏": "英雄",
}
_SHOP_SINGLE_TITLE = frozenset({"曜"})
# A known top-hat rendering confusion; it is only a trigger for a third
# reading, never an accepted alias or a fuzzy match.
_SHOP_INK_RECHECK = {
    "神巫云中神君": "神巫云中神看",
}
_SHOP_TITLE_INK_KERNEL = np.ones((15, 15), dtype=np.uint8)


def _shop_title_key(text):
    return "".join(re.findall(r"[\u3400-\u9fff0-9A-Za-z]", str(text))).casefold()


def _shop_ocr_recovery_enabled() -> bool:
    """Temporary opt-in for store name OCR; other OCR paths are unchanged."""
    return not lineups.ali_mode and os.environ.get("WXQ_SHOP_OCR_RECOVERY", "0") == "1"


def _recover_shop_titles(pending, results, *, allow_ocr=True):
    """Read unresolved slots only, with a scoped third check for fragile titles."""
    bands = {}
    crops = {}
    for index, card in pending:
        if results[index]["match_name"] is not None:
            continue
        # Full width avoids clipping long S2 variant prefixes/suffixes.
        _, y0, _, y1 = SHOP_NAME_ROI
        normal = card.resize((SHOP_CARD_W, SHOP_CARD_H))
        band = normal.crop((10, y0, 252, y1))
        gray = np.asarray(band.convert("L"))
        strokes = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, _SHOP_TITLE_INK_KERNEL)
        # True blank backs in the replay are below 210; the dimmed title was
        # above 1,390. Avoid OCR for blank/early reveal slots.
        if int((strokes > 26).sum()) < 650:
            continue
        if is_shop_fei(normal):
            results[index].update(
                kind="英雄", match_name="暃", name="暃", text="暃",
                line="牌名复核:暃", identify_method="字形+卡图",
            )
            continue
        if not allow_ocr:
            continue
        bands[index] = band
        for kind, strip in (("color", band), ("ink", Image.fromarray(strokes))):
            crops[f"{index}_{kind}"] = ImageOps.expand(
                strip.resize((484, 70), Image.Resampling.BICUBIC), border=10
            )
    if not crops:
        return
    catalog = {}
    for kind in ("英雄", "效果牌", "装备"):
        for item in wa.load_catalogs().get(kind, ()):
            name = str(item.get("name") or "")
            key = _shop_title_key(name)
            if key:
                catalog.setdefault(key, set()).add((kind, name))
    for name, kind in _SHOP_LIVE_TITLE_ADDITIONS.items():
        catalog.setdefault(_shop_title_key(name), set()).add((kind, name))
    try:
        readings = wa.read_visible_texts(crops, cjk_only=False, dedupe=False)
    except (RuntimeError, OSError, ValueError, KeyError):
        return

    def title_key(rows):
        eligible = {
            name for text, left, width in rows
            if .08 <= width <= .86 and .36 <= left + width / 2 <= .64
            and (
                len(name := _shop_title_key(text)) >= 2
                or (name in _SHOP_SINGLE_TITLE and width <= .15
                    and .44 <= left + width / 2 <= .56)
            )
        }
        return next(iter(eligible)) if len(eligible) == 1 else None

    confirmed = {}
    recheck = {}
    for index in bands:
        if results[index]["match_name"] is not None:
            continue
        color = title_key(readings.get(f"{index}_color", ()))
        ink = title_key(readings.get(f"{index}_ink", ()))
        exact = catalog.get(color, ())
        if len(exact) != 1:
            continue
        if color == ink and color not in _SHOP_SINGLE_TITLE:
            confirmed[index] = (next(iter(exact)), "双渲染精确OCR")
        elif (color == ink and color in _SHOP_SINGLE_TITLE) or (
            color in _SHOP_INK_RECHECK and ink == _SHOP_INK_RECHECK[color]
        ):
            recheck[index] = color
    if recheck:
        extra = {
            str(index): ImageOps.expand(
                ImageOps.autocontrast(bands[index].convert("L"), cutoff=3)
                .resize((484, 70), Image.Resampling.BICUBIC), border=10
            )
            for index in recheck
        }
        try:
            third = wa.read_visible_texts(extra, cjk_only=False, dedupe=False)
        except (RuntimeError, OSError, ValueError, KeyError):
            third = {}
        for index, expected in recheck.items():
            if title_key(third.get(str(index), ())) == expected:
                confirmed[index] = (next(iter(catalog[expected])), "限定灰度复核")

    for index, ((category, title), method) in confirmed.items():
        row = results[index]
        row.update(kind=category, match_name=title, name=title if category == "英雄" else None,
                   text=title, line=f"牌名复核:{title}", identify_method=method)
        # The template score is deliberately unchanged; standard purchase
        # validation still checks the fresh card-name template at dispatch.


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
        return action_regions.publish_cards(view,"shop",art.shop_heroes(view, fallback_slots or []))
    cards = []
    raw_cards = []
    for slot in slots:
        left = round(float(slot["x"]) * view.width)
        top = round(float(slot["y"]) * view.height)
        right = round((float(slot["x"]) + float(slot["w"])) * view.width)
        bottom = round((float(slot["y"]) + float(slot["h"])) * view.height)
        card = view.crop((left, top, max(left + 1, right), max(top + 1, bottom)))
        raw_cards.append(card)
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
    yao_conflicts: set[int] = set()
    for index, (slot, card) in enumerate(zip(slots, cards), start=1):
        sx,sy,sw,sh=(float(slot[k]) for k in ("x","y","w","h"))
        a,b,c,d=SHOP_NAME_ROI
        name_box=[sx+sw*a/SHOP_CARD_W,sy+sh*b/SHOP_CARD_H,
                  sx+sw*c/SHOP_CARD_W,sy+sh*d/SHOP_CARD_H]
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
                    "name_bbox_xyxy_normalized": name_box,
                "bbox_xyxy_normalized": [sx,sy,sx+sw,sy+sh],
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
        source = meta.get("来源") or ""
        if name == "影牙" and (source == "sift" or source.startswith(("居中","左右","左侧","右侧"))):
            yao_conflicts.add(index - 1)
        if source == "sift":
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
                "name_bbox_xyxy_normalized": name_box,
                "bbox_xyxy_normalized": [sx,sy,sx+sw,sy+sh],
                "special_card": meta.get("专项牌面"),
            }
        )
        if source.startswith(("居中","左右","左侧","右侧")):
            results[-1]["identify_method"] = source
    for i, row in enumerate(results):
        if row["match_name"] and i not in yao_conflicts:
            continue
        if (score := shop_yao_score(raw_cards[i])) is not None:
            row.update(
                kind="英雄", match_name="曜", name="曜", text="曜",
                score=score, hero_score=score, other_score=0.0,
                price=None, tier=None, special_card=None,
                line="牌名复核:曜", identify_method="曜人物+字形",
            )
    pending = [(i, raw_cards[i]) for i, row in enumerate(results) if not row["match_name"]]
    if pending:
        _recover_shop_titles(pending, results, allow_ocr=_shop_ocr_recovery_enabled())
    if os.environ.get("WXQ_SHOP_CENTER_RECOVERY", "1") == "1":
        from wanxiangqi_shop_center import match as match_center

        probe = getattr(recognizer, "_name_fit", None)
        ranked_probe = getattr(recognizer, "_name_fit_top", None)
        for i, row in enumerate(results):
            if row["match_name"]:
                continue
            raw = raw_cards[i]
            fallback = (
                (lambda: probe(raw if raw.size == (SHOP_CARD_W, SHOP_CARD_H)
                               else raw.resize((SHOP_CARD_W, SHOP_CARD_H))))
                if probe is not None and row.get("kind") != "牌背" else None
            )
            possible_back = row.get("kind") == "牌背"
            fixed_first = not possible_back and getattr(recognizer, "center_fixed_first", False) is True
            fixed_card = (raw if raw.size == (SHOP_CARD_W, SHOP_CARD_H)
                          else raw.resize((SHOP_CARD_W, SHOP_CARD_H))) if fixed_first else None
            hit = match_center(
                raw, fallback, possible_back=possible_back,
                skip_fixed=fixed_first, fixed_card=fixed_card,
                ranked_probe=(lambda: ranked_probe(fixed_card if fixed_card is not None else
                                                     raw.resize((SHOP_CARD_W,SHOP_CARD_H))))
                if ranked_probe is not None and not possible_back else None,
            )
            if hit is not None:
                name, kind, score, route = hit
                row.update(
                    kind=kind, match_name=name, name=name if kind=="英雄" else None,
                    text=name, score=score, hero_score=score if kind=="英雄" else 0.0,
                    other_score=score if kind!="英雄" else 0.0,
                    price=None, tier=None, line=f"居中复核:{name}", identify_method=route,
                )
    if os.environ.get("WXQ_SHOP_WIDE_SLIDE", "0") == "1":
        from wanxiangqi_shop_slide import align
        from wanxiangqi_shop_verify import NAME_BOX, subbox

        for row in results:
            if row["match_name"]:
                continue
            hit = align(view, row["bbox_xyxy_normalized"], _looks_like_card_back)
            if hit is None:
                continue
            name, kind, score, _, box = hit
            row.update(
                kind=kind, match_name=name, name=name if kind=="英雄" else None,
                text=name, score=score, hero_score=score if kind=="英雄" else 0.0,
                other_score=score if kind!="英雄" else 0.0,
                price=None, tier=None, line=f"滑动复核:{name}", identify_method="宽窗滑动+牌名",
                x=(box[0]+box[2])/2, bbox_xyxy_normalized=box,
                name_bbox_xyxy_normalized=subbox(box,NAME_BOX),
                crop_bbox_xyxy_normalized=box,
            )
    for row, slot in zip(results, shop_crop_slots(view.size)):
        if "crop_bbox_xyxy_normalized" in row:
            continue
        x, y, width, height = (slot[k] for k in ("x", "y", "w", "h"))
        row["crop_bbox_xyxy_normalized"] = [x, y, x + width, y + height]
    return action_regions.publish_cards(view,"shop",results)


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
    rank_line_checked = False
    for scale in ROUND_OCR_SCALES:
        piece = (crop if scale == 1 else crop.resize(
            (crop.width * scale, crop.height * scale), Image.LANCZOS))
        readings = wa.read_visible_texts(
            {"ranking": piece}, cjk_only=False, dedupe=False
        )["ranking"]
        for text, _, _ in readings:
            match = re.search(r"第\s*([1-8])\s*名", text)
            if match:
                return f"第{int(match.group(1))}名"
        if not any("RANKING" in text.upper() for text,_,_ in readings):
            continue
        saw_label = True
        if rank_line_checked:
            continue
        rank_line_checked = True
        # OCR 只返回 x 和宽度，不给 y。宽裁切中的血条数字不能拼到
        # RANKING 上；单独裁横幅标签同一行，再要求数字紧邻标签。
        line = view.crop((round(width*.38),round(height*.365),
                          round(width*.62),round(height*.410)))
        for factor in (2,3):
            zoom = line.resize((line.width*factor,line.height*factor),Image.LANCZOS)
            row = wa.read_visible_texts(
                {"rank_line":zoom},cjk_only=False,dedupe=False)["rank_line"]
            for txt,_,_ in row:
                explicit = re.fullmatch(r"\s*RANKING\s*([1-8])\s*",txt,re.I)
                if explicit:
                    return f"第{explicit.group(1)}名"
            labels = [(x,x+w) for txt,x,w in row if txt.strip().upper()=="RANKING" and w>0]
            candidates = [(x,num.strip()) for num,x,_ in row if re.fullmatch(r"[1-8]",num.strip())
                          and any(0<=x-right<=.14 for _,right in labels)]
            if candidates:
                return f"第{min(candidates)[1]}名"
        if any("尚未结束" in txt for txt,_,_ in readings):
            break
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
        # 压在翻牌页上面。必须由保护卡弹窗模板定位左侧取消。
        "probes": {"dialog": ("积分保护卡",)},
        "label": "取消使用积分保护卡",
        "detail": "弹窗左侧取消",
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
        "label": "赛后页面按 ESC+空格 返回",
        "detail": "赛后互动/阵容组合页面按 ESC+空格 返回",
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
        "click": None,
        "label": "等待手动选择棋手",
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
# 未知页面只操作本帧定位到完整边界的控件。文字、标题或空白位置不能单独授权。
UNKNOWN_SCREEN_BANDS = {
    "bottom_right": (0.60, 0.82, 0.40, 0.16),
    "bottom_center": (0.28, 0.82, 0.36, 0.16),
}
# "往前走"的按钮。命中越靠前越优先。
UNKNOWN_SCREEN_BUTTONS = ("开始游戏", "开始匹配", "前往大厅", "再来一局", "确定", "确认", "下一步", "继续", "知道了", "好的", "跳过")
# 同一条带里这些字绝不点:结算右下角的"继续观战"(OCR 还会读成"继续观占",
# 所以干脆连"观"字都不点)、弹窗里的"取消/不使用"。
UNKNOWN_SCREEN_NEVER = ("观", "取消", "不使用", "保护卡", "关闭")

# 匹配/结算/开局的过场(2026-11-29 用户要求"可识别后纯等待"):这些流程中
# 认不出的帧都是过场--加载插画(底部进度百分比)、匹配房间("正在匹配")、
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
        # 与 _band_crop 的整数裁剪原点一致，保留连通域实际范围。
        l = int(view.width*x0) + int(left)
        t = int(view.height*y0) + int(top)
        return frame_guard.LocatedPoint.from_pixels(
            view.size, (l, t, l + int(side_w), t + int(side_h))
        )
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
    """按底部按钮、角落 X 的顺序返回目标。无有效范围时保留等待状态。"""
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
            origin = (int(view.width*x0), int(view.height*y0))
            point = action_regions.text_target(view, crops[band], origin, left, width)
            if point is not None and point.bbox is None and keyword == "下一步":
                point = action_regions.next_pill(view, point)
            # 只有 OCR 时保留文字所在搜索带，供诊断使用。它不能充当点击范围。
            if point is None or point.bbox is None:
                if width <= 0 or left < 0 or left + width > 1:
                    continue
                point = frame_guard.LocatedPoint((x0 + (left + width/2)*w, y0 + h/2), None)
            actions.append({
                "label": f"点击「{word}」", "point": point, "action_bbox": point.bbox,
                "actionable": point.bbox is not None,
                "search_bbox": (x0 + left*w, y0, x0 + (left+width)*w, y0+h),
                "detail": f"未识别画面上的按钮（{keyword}）",
            })
    # 页面标题只说明当前页面，不能证明左上角固定位置有返回键。
    for corner, band in UNKNOWN_X_BANDS.items():
        point = find_close_x(view, band)
        if point is None or _x_is_text(point, band, readings.get(corner, [])):
            continue
        where = "左上角" if corner == "top_left" else "右上角"
        actions.append(
            {
                "label": "关闭未知弹窗",
                "point": point, "action_bbox": point.bbox,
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


def _dispatch_unknown(player, frame, actions):
    """只给本帧的有效按钮派发一次点击。帧失效或窗口被遮挡时不推进候选序号。"""
    candidates = []
    for action in actions:
        if not action.get("actionable", True):
            continue
        point = action.get("point")
        box = frame_guard.xyxy(action.get("action_bbox") or getattr(point, "bbox", None))
        if point is not None and box and frame_guard.contains(box, point):
            candidates.append((action, point, box))
    if not candidates:
        detail = actions[0].get("detail") if actions and actions[0].get("point") is None else None
        player.talk(f"未识别画面：{detail or '没有完整按钮范围，等待下一帧'}")
        return False
    screen = wa.screen_key(frame.view)
    if screen != player.unknown_screen_key:
        player.unknown_screen_key = screen
        player.unknown_tries = 0
    action, point, box = candidates[player.unknown_tries % len(candidates)]
    wa.set_action_context(f"第{max(1, player.rounds)}回合 未识别画面")
    try:
        sent = act.click(
            frame.rect, point, action["label"], execute=player.execute, owner=player.owner,
            detail=action["detail"], frame=frame, target_bbox=box,
        )
    except (wa.GameWindowBlocked, frame_guard.ActionCancelled) as exc:
        player.talk(f"跳过:{exc}")
        return False
    if sent:
        player.unknown_tries += 1
    return sent


def read_unknown_screen(view: Image.Image) -> dict[str, Any] | None:
    """认不出来的画面上第一个能按的东西;没有返回 None 并等待下一帧。"""
    actions = unknown_screen_actions(view)
    return actions[0] if actions else None


def real_prep_frame(
    view: Image.Image, config: dict[str, Any] | None = None
) -> bool:
    """缺少回合号时，靠备战控件和可读的备战席确认备战，不看卡牌尺寸。"""
    if state_rules.battle_stats_visible(view) or not _prep_button_visible(view):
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
    备战顶栏也会被横幅盖住；需同时确认备战控件和可读的备战席。
    已确认的战斗或待确认棋盘阶段不会走点空白兜底。
    """
    if rounds is not None or screen is not None or state in scene_bridge.WAIT_STATES:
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


def _wide_hero_choice(view: Image.Image) -> list[dict[str, Any]]:
    """全尺寸英雄三选一：三个大卡名在 y=.27，不是顶栏或店牌名。"""
    width, height = view.size
    if not 1.55 <= width / height <= 1.64:
        return []
    names = {
        normalize(str(item.get("name", ""))): item
        for item in wa.load_catalogs().get("英雄", [])
    }
    # 原目录缺失，但已由实机英雄三选一的牌面核对名称；不补猜技能或数值。
    names.setdefault("金蝉", {"name": "金蝉"})
    centres = (.291, .500, .709)
    crops = {}
    for slot, x in enumerate(centres):
        crop = view.crop((int((x-.048)*width), int(.245*height),
                          int((x+.048)*width), int(.294*height)))
        scale = max(1.0, 115 / crop.height)
        crops[str(slot)] = crop.resize((round(crop.width*scale), round(crop.height*scale)),
                                       Image.Resampling.LANCZOS)
    readings = wa.read_visible_texts(crops, cjk_only=False, dedupe=False)
    options = []
    for slot, x in enumerate(centres):
        hits = {
            name for text, _, _ in readings.get(str(slot), [])
            if (name := normalize(text)) in names
        }
        if len(hits) != 1:
            return []
        name = next(iter(hits))
        options.append({"text": name, "centre": x*width,
                        "wide_slot": slot, "click_y": .18,
                        # Keep a small inset inside the observed 1.60:1 card face.
                        # The old .63 bottom included the animated board.
                        "bbox_xyxy_normalized": (x-.096,.022,x+.096,.450),
                        "match": {"category": "英雄", "item": names[name], "score": 1.0}})
    if len({option["text"] for option in options}) != 3:
        return []
    return options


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
    choice_layout = action_regions.choice_card_layout(view)
    wide = _wide_hero_choice(view) if choice_layout is None or choice_layout[0]==3 else []
    if wide:
        return wide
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
        cleaned = normalize(text)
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
    if view.width / view.height >= 1.70 or getattr(screen.get("click"), "bbox", None):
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
    if lineups.ali_mode:
        return None, {}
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
    if lineups.ali_mode:
        return None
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
    login.LOADING: (STATE_LOBBY, "局外·启动加载中"),
    "局外-成就达成": ("局外", "局外·成就达成"),
    "局外-翻牌-自动获奖规则": ("局外", "局外·自动获奖规则"),
    "局外-匹配中": ("局外", "局外·正在匹配"),
    "局外-匹配成功-等待其他人": ("局外", "局外·匹配成功等待其他人"),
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
        if settlement_button is None and getattr(rule,"exit_point",None) is None:
            return "战斗", None
    if label == "未识别":
        if lineups.ali_mode:
            return "未识别", None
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
                view, ("现在退出", "立即结算", "下一步", "继续游戏", "返回游戏", "退出游戏"), prefer_words=True
            )
        except Exception:
            found = None
        if found is None:
            try:
                found = find_text_button(view,("继续游戏","返回游戏","退出游戏"),
                                         band=(.18,.32,.64,.50))
            except (RuntimeError,OSError,ValueError):
                found = None
        if found is not None:
            word, point = found
            if word in {"继续游戏","返回游戏","退出游戏"}:
                controls=getattr(point,"sibling_controls",{})
                if not controls:
                    return "未识别",None
                # Geometry only. Exposing a button does not change pause/exit policy.
                return STATE_PREGAME, {"name":"局内·暂停菜单","state":STATE_PREGAME,
                                       "observed_controls":controls}
            screen_name = "局外·段位结算" if word == "下一步" else "局外·结算选择"
            for screen in OUTSIDE_SCREENS:
                if screen["name"] == screen_name:
                    return str(screen["state"]), {**screen, "button_match":found}
        return "未识别", None
    if label in ("局外-结算-王牌展示", "局外-结算-段位得分") and getattr(rule,"reward_next_point",None) is not None:
        point=rule.reward_next_point
        return STATE_LOBBY, {"name":"局外·王牌展示" if label.endswith("王牌展示") else "局外·段位得分",
                             "state":STATE_LOBBY,"click":point,"label":"下一步","action_bbox":point.bbox}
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
                if screen_name == "局外·结算选择" and getattr(rule, "exit_point", None) is not None:
                    exit_label = "立即结算" if label == "战斗结束-等其他玩家" else "现在退出"
                    screen = {**screen, "click": rule.exit_point, "label": exit_label}
                    screen.pop("text_click", None)
                elif label == "局外-结算-名次一览" and getattr(rule, "replay_point", None) is not None:
                    screen = {**screen, "click": rule.replay_point, "label": "再来一局"}
                    screen.pop("text_click", None)
                if lineups.ali_mode and screen.get("click") is not None:
                    # A whole-scene label is not current-screen button evidence.
                    # Never use a legacy fixed click to act on a missing button.
                    proven = any(getattr(rule,field,None) is not None for field in
                        ("start_point","match_start_point","match_confirm_point","exit_point","replay_point","reward_next_point","close_point"))
                    if not proven:
                        screen={**screen,"click":None,"label":"等待目标按钮识别"}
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


def _auction_phase_text(view: Image.Image) -> str:
    """Distinguish explicit bidding, explicit waiting, and unreadable phase."""
    try:
        crops = _outside_crops(view)
        names = (*AUCTION_TITLE_BANDS, *AUCTION_STATUS_BANDS, *AUCTION_BID_BANDS)
        readings = wa.read_visible_texts(
            {name: crops[name] for name in names}, cjk_only=False, dedupe=True
        )
    except Exception:
        return "unknown"
    status = " ".join(t.replace(" ", "") for name in (*AUCTION_TITLE_BANDS,*AUCTION_STATUS_BANDS)
                      for t, _x, _w in readings.get(name, ()))
    if any(x in status for x in ("等待", "预览", "结束", "完成", "未开启")):
        return "waiting"
    bids = [t.replace(" ", "") for name in AUCTION_BID_BANDS for t, _x, _w in readings.get(name, ())]
    if any(re.fullmatch(r"(?:\d+)?出价(?:\d+)?", t) for t in bids):
        return "active"
    if "拍卖开启" not in status and not re.search(r"竞拍(?:中|\d)", status):
        return "unknown"
    try:
        return "active" if _auction_row_count(view) >= 4 else "unknown"
    except Exception:
        return "unknown"


def _prep_button_words(view: Image.Image) -> set[str]:
    """只读现版右下角准备按钮的位置。"""
    w,h=view.size
    if not 1.50 <= w/h < 1.70:
        return set()
    box=(int(.885*w),int(.752*h),int(.975*w),int(.821*h))
    patch = view.crop(box).convert("RGB")
    # Text is bright neutral; skip OCR when the right-hand glyph region is dark.
    glyph = np.asarray(patch)[:, patch.width // 2:, :]
    if np.count_nonzero(glyph.min(axis=2) > 193) < glyph.shape[0] * glyph.shape[1] * .012:
        return set()
    try:
        rows=wa.read_visible_texts({"prep":patch.resize((180,90))},
                                   cjk_only=True,dedupe=True)["prep"]
    except Exception:
        return set()
    return {re.sub(r"[^一-鿿]", "", text) for text, *_ in rows}


def _confirmed_prep_text(view: Image.Image) -> bool:
    words = _prep_button_words(view)
    return not any("取消" in word for word in words) and bool(words & {"准备", "开战"})


def _confirmed_central_talent(view: Image.Image) -> bool:
    """左侧轨道相同，用三张卡的说明区和中央卡名区分天赋选择与详情。"""
    hsv = cv2.cvtColor(np.asarray(view.convert("RGB")), cv2.COLOR_RGB2HSV)
    if not _talent_columns(hsv):
        return False
    # 已确认左侧详情轨道时，一张亮边天赋加两张暗色装备是奖励说明。
    gray = np.asarray(view.convert("L").resize((720,450)), dtype=np.int16)
    diff = np.diff(gray, axis=0)
    rims = [diff[298:305,x-45:x+45].mean(axis=1).max() for x in (219,375,524)]
    if min(rims) >= 55:
        # 三张独立完整卡框可确认选择页，即使 OCR 暂时读不到牌名。
        slots = [{"centre":x*view.width/720} for x in (219,375,524)]
        action_regions.talent_card_boxes(view.copy(), slots)
        if all(action_regions.card_bounds(slot) for slot in slots):
            return True
    if rims[0] >= 55 and max(rims[1:]) < 35:
        return False
    options = wa.read_selection_options(view, wa.talent_band({}), _talent_catalogs())
    slots = set()
    for option in options:
        match = option.get("match") or {}
        if match.get("category") not in {"天赋牌", "装备"}:
            continue
        centre = float(option["centre"]) / view.width
        for slot, x in enumerate((.305, .516, .728)):
            if abs(centre-x) <= .055:
                slots.add(slot)
    return len(slots) >= 2


def read_frame_state(
    view: Image.Image, rule: state_rules.StateRuleResult | None, *, vote: dict | None = None,
    foreground_hint=None,
) -> tuple[int | None, str, dict[str, Any] | None]:
    if (actual_cancel:=protection_cancel_point(view)) is not None:
        return None,STATE_LOBBY,{
            "name":"局外·积分保护卡弹窗","state":STATE_LOBBY,
            "click":actual_cancel,"label":"取消使用积分保护卡",
            "action_bbox":getattr(actual_cancel,"bbox",None),
        }
    if (getattr(rule, "settlement_confirmed", False)
            and (exit_point := getattr(rule, "exit_point", None)) is not None
            and (getattr(rule, "watch_point", None) is not None
                 or getattr(rule, "label", None) == state_rules.TOP_THREE_SETTLEMENT
                 and getattr(rule, "rank", None) == "第3名")
            and (box := frame_guard.xyxy(getattr(exit_point, "bbox", None))) is not None):
        state, screen = detect_state(view, rule=rule)
        if screen is not None and screen.get("name") == "局外·结算选择":
            # The preceding "尚未结束" confirmation and the medal page both
            # use the exit label, but are distinct actions.
            if getattr(rule, "rank", None) == "第3名":
                return None, state, dict(screen, name="局外·第三名结算", action_bbox=box, rank="第3名")
            return None, state, dict(screen, action_bbox=box)
    # Face-down cards are a real selection overlay, not the battlefield
    # behind them. Never dismiss or click a hidden candidate as a preview.
    if getattr(rule, "label", None) == state_rules.TALENT_BACK_WAIT:
        return None, STATE_TALENT, None
    if (getattr(rule, "label", None) == state_rules.HERO_FOUR_CHOICE
            and getattr(rule, "selection_kind", None) == "英雄"):
        return None, scene_bridge.SELECTION, None
    # 右上已展开的伤害统计是战斗的充分条件；不等棋盘、按钮或整屏分类投票。
    stats_visible = state_rules.battle_stats_visible(view)
    if vote is not None:
        vote["battle_stats_verified"] = stats_visible
    if stats_visible:
        return read_round(view), STATE_BATTLE, None
    foreground,foreground_close = (live_foreground(view) if foreground_hint is None else foreground_hint)
    if foreground == "auction_curtain":
        return None, scene_bridge.AUCTION_CURTAIN, None
    if foreground == "upgrade_detail":
        return None, STATE_PREGAME, {
            "name":"局内·人口提升详情", "state":STATE_PREGAME,
            "click":foreground_close, "label":"关闭人口提升详情",
            "action_bbox":getattr(foreground_close, "bbox", None),
        }
    if foreground == "talent_reward_detail":
        return None, STATE_PREGAME, {
            "name":"局内·左侧天赋详情", "state":STATE_PREGAME,
            "click":foreground_close, "label":"关闭左侧天赋详情",
            "action_bbox":getattr(foreground_close,"bbox",None),
            "context_boxes":((.255,.482,.350,.527),(.470,.475,.575,.523)),
        }
    if foreground == "talent_detail":
        if _confirmed_central_talent(view):
            return read_round(view), STATE_TALENT, None
        # There is no dedicated X on this overlay. Existing replay confirms
        # the quiet, upper board backdrop dismisses it. Verify both the safe
        # click surface and the card-title proof before sending a random tap.
        return None, STATE_PREGAME, {
            "name":"局内·左侧天赋详情", "state":STATE_PREGAME,
            "click":foreground_close, "label":"关闭左侧天赋详情",
            "action_bbox":(.494,.094,.530,.121),
            "context_boxes":((.248,.475,.368,.527),),
        }
    if foreground == "hero_inspect":
        return None, STATE_PREGAME, {
            "name":"局内·英雄资料侧栏", "state":STATE_PREGAME,
            "click":foreground_close, "label":"关闭英雄资料侧栏",
            "action_bbox":getattr(foreground_close, "bbox", None),
        }
    if foreground == "upper_five_cards":
        # Layout recognizer confirms the wide preview and its in-board HUD;
        # this is an explicit backdrop hit target, not any of the five cards.
        # Keep two stable card title strips bound to this same recognition frame.
        return None, STATE_PREGAME, {
            "name":"局内·顶部五卡预览", "state":STATE_PREGAME,
            "click":foreground_close, "label":"关闭顶部五卡预览",
            "action_bbox":(.501,.793,.539,.815),
            "context_boxes":((.079,.255,.152,.281),(.861,.255,.934,.281)),
        }
    if foreground == "lineup":
        return None, STATE_PREGAME, {
            "name":"局内·阵容预选", "state":STATE_PREGAME,
            "click":foreground_close, "label":"关闭阵容预选面板",
            "action_bbox":getattr(foreground_close, "bbox", None) or (.024,.005,.091,.064),
        }
    if vote is None:
        vote = scene_bridge.read_votes(view)
    if getattr(rule,"label",None)=="局外-积分保护卡使用":
        return None, scene_bridge.SCENE_WAIT, None
    state, screen = detect_state(view, rule=rule)
    hud_reader = _ali_player_hud_reader if lineups.ali_mode else None
    hud_phase = scene_bridge.ali_hud_phase(
        state, screen, rule, vote, lambda: hud_reader(view) if hud_reader else None)
    if hud_phase is not None:
        state = hud_phase
    elif vote:
        state, screen = scene_bridge.select_state(
            state, screen, rule, vote,
            ready_visible=lambda: _prep_button_visible(view),
            auction_phase_text=lambda: _auction_phase_text(view),
            prep_exact_text=lambda: _confirmed_prep_text(view),
            folded_board_visible=lambda: state_rules.folded_board_hud_visible(view),
            open_shop_ready=lineups.ali_mode,
        )
    if screen is not None and screen.get("click") is not None:
        point=screen["click"]
        bbox=action_regions.button(SimpleNamespace(screen=screen, rule=rule, state=state),
                                   point,str(screen.get("label") or ""),{})
        if screen.get("text_click") and not getattr(point,"bbox",None):
            found = screen.get("button_match") or find_text_button(view, tuple(screen["text_click"]))
            if found is not None:
                label,point = found
                bbox = getattr(point,"bbox",None) or (bbox if bbox and frame_guard.contains(bbox,point) else None)
                screen=dict(screen,click=point,label=label,text_button_located=True)
            elif screen.get("name") == "局外·结算选择":
                bbox = None
        if screen.get("name") in {"局外·段位得分","局外·段位结算"} and screen.get("label")=="下一步":
            control=action_regions.next_pill(view,point)
            # The OCR point may be in surrounding white light; use pill center.
            screen=dict(screen,click=control,action_bbox=getattr(control,"bbox",None))
        else:
            if bbox is None and screen.get("name") in {
                "局外·匹配成功选队伍", "局外·加入队伍确认", "局外·队友仍在战斗",
            }:
                # 旧版配置只给了大致位置，必须在当前画面量到按钮轮廓。
                bbox = action_regions.text_control_bbox(view, point)
            if bbox is not None:
                screen = dict(screen, click=frame_guard.LocatedPoint(point, bbox)
                              if getattr(point, "bbox", None) != bbox else point,
                              action_bbox=bbox)
    # 天赋仍需要回合号：主循环用它判断是否需要先探测锦囊选择框。
    # 已确认的屏幕有自己的处理分支，回合号不参与该分支的判断。
    if screen is not None or state in (STATE_AUCTION, state_rules.ROUND_CONFIRMATION,
                                       scene_bridge.SELECTION, *state_rules.REVIEW_WAIT_STATES,
                                       *scene_bridge.WAIT_STATES):
        return None, state, screen
    return read_round(view), state, screen


from wanxiangqi.latest_frame import FramePending
from wanxiangqi.scene_heartbeat import Scene, SceneHeartbeat


def _read_scene(view, previous=None):
    if lineups.ali_mode and (choices := ali_observation.maple_choices(view)):
        return Scene(None, ali_observation.MAPLE_STATE, None, None, {"maple_choices": choices})
    foreground_hint = (None, None)
    settlement = None
    vote = {}
    try:
        settlement = state_rules.paired_settlement(view)
        if settlement is None:
            foreground_hint = live_foreground(view, previous)
    except Exception:
        pass
    rule = settlement
    if settlement is None and not foreground_hint[0] and lineups.ali_mode:
        local = state_rules.local_outside_rule(view, infer_fixed=True)
        if local is not None:
            _, state, screen = read_frame_state(view,local,vote={},foreground_hint=(None,None))
            if screen is not None:
                return Scene(None,state,screen,local,{"local_outside_button": True})
    if settlement is None and not foreground_hint[0]:
        vote = scene_bridge.read_votes(view)
        preference = scene_bridge.preferred_template_bank(previous, vote)
        try:
            rule = state_rules.judge(view, settlement_checked=True, **({"outside_checked":True} if lineups.ali_mode else {}), **(
                {"prefer_bank": preference} if preference is not None else {}))
        except Exception:
            rule = None
    rounds, state, screen = read_frame_state(view, rule, vote=vote, foreground_hint=foreground_hint)
    if screen is None and state in (STATE_PREP, STATE_BATTLE):
        vote["heartbeat_shop_icon"] = state_rules.heartbeat_shop_icon_visible(view)
    return Scene(rounds, state, screen, rule, vote)


def _read_scene_background(view):
    from annotate_bench import independent_scene_ocr
    previous = Frame._last_fit_scene if time.monotonic()-Frame._last_fit_at < 8 else None
    with independent_scene_ocr():
        return _read_scene(view, previous)


_ali_player_hud_reader = None
_ali_current_board_reader = None


def _heartbeat_board(scene):
    return (scene.state in (STATE_PREP, STATE_BATTLE) and scene.screen is None
            and scene.round is not None
            and (getattr(scene.rule, "shop_open", None) is not None
                 or (scene.state == STATE_PREP and scene.vote.get("direct_hud_phase") is True))
            and (scene.vote.get("board_context", {}).get("confirmed")
                 or scene.vote.get("prep_controls_verified")
                 or scene.vote.get("ali_hud_verified")))


def _ali_battlefield_board(scene):
    if (scene.state not in (STATE_PREP, STATE_BATTLE) or scene.screen is not None
            or getattr(scene.rule, "selection_kind", None) is not None):
        return False
    return bool(scene.vote.get("ali_hud_verified")
                or scene.vote.get("board_context", {}).get("confirmed")
                or scene.vote.get("prep_controls_verified")
                or (scene.state == STATE_BATTLE and scene.vote.get("battle_stats_verified")))


# Only the live launcher installs this; offline and explicit capture stay compatible.
_take_live_frame = None


class Frame:
    _last_fit_scene = None
    _last_fit_at = 0.0

    @property
    def targets(self):
        """Normalized XYXY targets from this screenshot and its scoped readers."""
        return action_regions.targets(self)

    @property
    def path(self):
        # Most consumers use in-memory view. Only legacy path-based readers
        # materialize this exact frame, never a later producer capture.
        if self._path is None:
            self._path = wa.new_capture_path()
            self.view.save(self._path)
        return self._path

    @path.setter
    def path(self, value):
        self._path = value

    def __init__(self, execute: bool = False, read_state: bool = True, *, heartbeat=None, observe=False, capture_only=False) -> None:
        """截一帧游戏画面。

        ``read_state=False`` 只截画面、不读"第N回合"和画面状态:动作之后
        单纯为了核对备战席/商店而截的帧用这个,省掉一次全屏状态识别。
        """
        if read_state and _take_live_frame is not None:
            shot = _take_live_frame(wa.capture_deadline())
            self._path = None
            self.view = shot.view
            self.scale = 1.0
            self.bounds = (0., 0., float(self.view.width), float(self.view.height))
            self.box = (0, 0, self.view.width, self.view.height)
            self.rect = wa.box_rect(self.box, self.scale)
            wa.note_frame_geometry(self.bounds, self.rect)
            wa.adopt_queued_capture(shot.stamp)
            self.capture_stamp = shot.stamp
            self.captured_at = time.time() - max(0.,wa.monotonic_shared()-shot.stamp)
            wa.note_frame_view(self.view)
        else:
            if not wa._same_window_owner(wa.frontmost_app(), wa.WINDOW_OWNER):
                if observe:
                    raise FramePending("旁观等待游戏回到前台")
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
            self.capture_stamp = wa.last_capture_time()
            lag = max(0.0, wa.monotonic_shared() - self.capture_stamp)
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
        if capture_only:
            # The battlefield owner will classify this exact screenshot.
            self.scene_hold = False
            self.rule = None
            self._set_rule_fields()
            self.round, self.state, self.screen = None, "未识别", None
            self.visual_vote = {}
            return
        if not read_state:
            # Explicit recaptures and offline tools keep their original template semantics.
            try:
                self.rule = state_rules.judge(self.view)
            except Exception:
                self.rule = None
            self._set_rule_fields()
            self.round = None
            self.state, self.screen = "", None
            return

        self.classify_scene(heartbeat)

    def classify_scene(self, heartbeat=None):
        """Full foreground route; also used for a raw handoff from battlefield."""
        self.scene_hold = False
        mode, scene = (heartbeat.observe(self.view, self.capture_stamp) if heartbeat is not None
                       else ("sync", None))
        if mode == "cached":
            # This tiny current-frame title crop is sufficient proof of combat.
            # A mismatch must stop the stale phase from sending any input.
            if (state_rules.battle_stats_visible(self.view)
                    != bool(scene.vote.get("battle_stats_verified"))
                or ("heartbeat_shop_icon" in scene.vote
                    and state_rules.heartbeat_shop_icon_visible(self.view)
                    != scene.vote["heartbeat_shop_icon"])):
                heartbeat.signal_change(self.view, self.capture_stamp)
                mode = "hold"
        if lineups.ali_mode and heartbeat is not None:
            changed_scene = heartbeat.take_scene_update()
            if changed_scene is not None:
                log_timing(f"心跳通知：画面变更为 {(changed_scene.screen or {}).get('name') or changed_scene.state}")
        if (mode in {"hold", "sync"} and lineups.ali_mode and heartbeat is not None
                and _ali_current_board_reader is not None):
            started = time.perf_counter()
            choices = ali_observation.maple_choices(self.view)
            if choices:
                scene = Scene(None,ali_observation.MAPLE_STATE,None,None,{"maple_choices":choices})
                heartbeat.seed(self.view,self.capture_stamp,scene)
                mode = "current"
            else:
                try:
                    proven = _ali_current_board_reader(self.view)
                except (OSError, ValueError, RuntimeError):
                    proven = None
                if proven is not None and _heartbeat_board(proven):
                    if mode == "hold":
                        heartbeat.accept_current(self.view,self.capture_stamp,proven)
                    else:
                        heartbeat.seed(self.view,self.capture_stamp,proven)
                    mode,scene = "current",proven
                    log_timing(f"耗时[当前帧棋盘快判]:{time.perf_counter()-started:.3f}秒")
                # On a known-board transition an independent heartbeat job already
                # owns the full classifier. Hold this frame on an inconclusive fast probe.
                # Cold-start or a positively identified non-board scene still go via sync.
        if mode == "hold":
            self.scene_hold = True
            self.rule = None
            self._set_rule_fields()
            self.round, self.state, self.screen = None, scene_bridge.SCENE_WAIT, None
            self.visual_vote = {}
            return
        if mode == "sync":
            previous = Frame._last_fit_scene if time.monotonic()-Frame._last_fit_at < 8 else None
            scene = _read_scene(self.view, previous)
            if heartbeat is not None:
                if not (lineups.ali_mode and heartbeat.accept_current(self.view,self.capture_stamp,scene)):
                    heartbeat.seed(self.view, self.capture_stamp, scene)
        self.apply_scene(scene, cached=mode == "cached")

    def apply_scene(self, scene, *, cached=False):
        """Attach recognition and coordinates to the frame they came from."""
        self.scene_hold = False
        self.rule = (SimpleNamespace(**{key: getattr(scene.rule, key, None) for key in
                       ("label", "state", "shop_open", "shop_locked", "battle", "talent_color")})
                     if cached else scene.rule)
        self._set_rule_fields()
        # No published screen/point gets carried across frames: cached mode is
        # restricted to board-only phase/round and this view owns all targets.
        self.round, self.state, self.screen = scene.round, scene.state, scene.screen
        self.visual_vote = dict(scene.vote)
        action_regions.publish_scene(self,_auction_config(),shop_visible=self.rule_shop_open)
        if self.state not in {"未识别", *scene_bridge.WAIT_STATES}:
            Frame._last_fit_scene = str((self.screen or {}).get("name") or self.state)
            Frame._last_fit_at = time.monotonic()

    def _set_rule_fields(self):
        self.rule_state = getattr(self.rule, "state", None)
        self.rule_shop_open = getattr(self.rule, "shop_open", None)
        self.rule_battle = getattr(self.rule, "battle", None)
        self.talent_color = getattr(self.rule, "talent_color", None)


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
    item = match.get("item") or {}
    name = str(item.get("name") or "")
    if not s2_catalog.hero_card(name):
        return ""  # old template is not an actionable hero
    # Strategy counts/positions retain the user's short aliases. The catalog
    # item still carries the exact formal S2 rawId and canonical name.
    return str(s2_catalog.hero_strategy_name(name))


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
EFFECT_POUCH = EFFECT_POUCH_NAME
# \u76ee\u5f55\u91cc\u6ca1\u6709\u3001\u4f46\u786e\u8ba4\u662f\u201c\u76f4\u63a5\u4f7f\u7528\u578b\u9526\u56ca\u201d\u7684\u724c\uff1a\u62d6\u5230\u6218\u573a\u7acb\u5373\u751f\u6548\uff0c\u4e0d\u5f39\u9009\u62e9\u6846\u3002
DIRECT_USE_EFFECT_NAMES = frozenset({"\u542c\u5929\u7531\u547d"})


def _is_effect_pouch(text: str) -> bool:
    return bool(EFFECT_POUCH.match(re.sub(r"\s+", "", str(text))))


def count_effect_pouches(cards) -> int:
    return sum(_is_effect_pouch(_effect_use_name(card)) for card in cards)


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
        label = str(hero.get("match_name") or "")
        info = priority.get(label)
        if info is None or not s2_catalog.current_shop_identity(label):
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
    raw = normalize(read)
    target = normalize(wanted)
    if not raw or not target:
        return False
    if raw == target:
        return True
    if len(target) >= 4 and len(raw) >= 3:
        if raw in target or target in raw:
            return True
        return wa._similar_name(raw, target, 3)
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


_BENCH_PREHEAT = threading.Event()
_BENCH_PREHEAT_LOCK = threading.Lock()
_BENCH_PREHEAT_AGAIN = False


def _warm_bench_recognition(shared_recognizer: Any, *, after_reset: bool = False) -> None:
    global _BENCH_PREHEAT_AGAIN
    module = _bench_identify_module()
    if not module or not hasattr(module,"warm_reference_data"):
        return
    with _BENCH_PREHEAT_LOCK:
        if _BENCH_PREHEAT.is_set():
            _BENCH_PREHEAT_AGAIN |= after_reset
            return
        _BENCH_PREHEAT.set()

    def warm() -> None:
        global _BENCH_PREHEAT_AGAIN
        while True:
            started = time.monotonic()
            try:
                module.warm_reference_data(shared_recognizer)
                log_timing(f"备战席模板后台预热完成:{time.monotonic()-started:.3f}秒")
            except Exception as exc:
                log_timing(f"备战席模板预热未完成，仍可按需加载:{exc}")
            with _BENCH_PREHEAT_LOCK:
                if _BENCH_PREHEAT_AGAIN:
                    _BENCH_PREHEAT_AGAIN = False
                    continue
                _BENCH_PREHEAT.clear()
                return

    threading.Thread(target=warm,name="bench-template-warm",daemon=True).start()


def _bench_cards_from_pipeline(frame: Frame) -> list[dict[str, Any]] | None:
    """使用本帧新卡框。不确定画面和确认空席不能混为一谈。"""
    module = _bench_identify_module()
    if module is None or not hasattr(module, "identify_pil"):
        return None
    kwargs = {"action_epoch": wa.capture_deadline()}
    state = getattr(frame, "state", None)
    rule = getattr(frame, "rule", None)
    # The lightweight post-action capture already runs state_rules. Only its
    # dedicated board result (not other overlays marked as “备战”) can confirm
    # an empty bench without a full scene classification.
    followup_board = (
        state == ""
        and getattr(rule, "state", None) in (STATE_PREP, STATE_BATTLE)
        and getattr(rule, "shop_open", None) is not None
        and getattr(rule, "selection_kind", None) is None
    )
    if state in (STATE_PREP, STATE_BATTLE) or followup_board:
        kwargs["board_confirmed"] = True
    result = module.identify_pil(frame.view, "frame", **kwargs)
    if result.get("geometry_state") in ("partial", "unconfirmed"):
        return None
    if int(result.get("slot_count") or 0) <= 0:
        return []
    catalogs = wa.load_catalogs()
    width, height = frame.view.size
    cards: list[dict[str, Any]] = []
    for item in result.get("cards", []):
        maple = (lineups.ali_mode and state == STATE_PREP
                 and ali_observation.maple_hand(frame.view, item))
        if item.get("disabled") and not maple:
            continue
        name = "枫叶舞" if maple else str(item.get("name") or "")
        if name == "未识别":
            name = ""
        bbox = item.get("bbox_xywh_normalized") or [0.0, 0.0, 0.0, 0.0]
        x, y, w, h = (float(value) for value in list(bbox)[:4])
        match = wa._option_match(name, catalogs) if name else None
        item_name = str((match or {}).get("item", {}).get("name") or "")
        card_meta = item.get("special_card")
        if _is_effect_pouch(name):
            match = None  # A container must never fuzzy-match a different effect.
            item_name = ""
        if card_meta and (normalize(name) != normalize(item_name)
                          or (match or {}).get("category") == "英雄"):
            # A known special card must not be fuzzily remapped to a hero.
            match = None
            item_name = ""
        catalog_exact = bool(item_name and (normalize(name)==normalize(item_name)
            or ((match or {}).get("category")=="英雄" and
                s2_catalog.exact_hero_alias(name,(match or {}).get("item") or {}))))
        if (lineups.ali_mode and not card_meta and (match or {}).get("category")=="英雄"
                and ali.name(name)==ali.ENGINE and ali.name(item_name)==ali.ENGINE):
            # S2 bench art returns the full title, the hero catalog uses the short name.
            catalog_exact = True
        cards.append(
            {
                "text": name,
                "centre": (x + w / 2) * width,
                "centre_y": (y + h / 2) * height,
                "match": match,
                "match_name": name or None,
                "score": float(item.get("score") or 0.0),
                "catalog_exact": catalog_exact,
                "ali_maple_verified": maple,
                "identify_method": item.get("method"),
                "special_card": card_meta,
                "name_bbox_xyxy_normalized": item.get("name_bbox_xyxy_normalized"),
                "bbox_xyxy_normalized": item.get("bbox_xyxy_normalized"),
                "crop_bbox_xyxy_normalized": item.get("crop_bbox_xyxy_normalized"),
                "bbox": [x, y, w, h],
                "identify_index": item.get("index"),
                "geometry_kind": item.get("geometry_kind"),
                "visible_width_px": item.get("visible_width_px"),
                "full_width_px": item.get("full_width_px"),
                "display_ratio": item.get("display_ratio"),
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
                    target_stale=True,
                    text=old_text,
                    match=old.get("match"),
                    match_name=old.get("match_name"),
                    catalog_exact=old.get("catalog_exact", False),
                    special_card=old.get("special_card"),
                    identify_method=old.get("identify_method"),
                )
            elif text and old_text and text != old_text:
                if previous.get("pending", {}).get(index) == text:
                    pass  # 新名字连续两帧一致：接受
                else:
                    current.update(
                        target_stale=True,
                    text=old_text,
                        match=old.get("match"),
                        match_name=old.get("match_name"),
                        catalog_exact=old.get("catalog_exact", False),
                        special_card=old.get("special_card"),
                        identify_method=old.get("identify_method"),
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

    几何未确认时不出目标；只有确认空席的空列表才表示 0 张。
    读数再经过跨帧稳定，避免同一画面一帧正确、一帧错误。
    """
    if not hasattr(frame, "_board_bench_cards"):
        try:
            cards = _bench_cards_from_pipeline(frame)
        except Exception as exc:
            print(f"备战席识别管线失败:{exc}", flush=True)
            cards = None
        frame._board_bench_readable = cards is not None
        if not cards:
            reset_bench_recognition()
            frame._board_bench_cards = []
        else:
            frame._board_bench_cards = action_regions.publish_cards(
                frame, "bench", _stabilize_bench_cards(cards))
    return frame._board_bench_cards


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
    l,t=offset_x+best_location[0],offset_y+best_location[1]
    return best_score,frame_guard.LocatedPoint(centre,
        (l/full_width,t/full_height,(l+best_shape[1])/full_width,(t+best_shape[0])/full_height))


_KNOWN_NAMES: set[str] | None = None


def _known_names() -> set[str]:
    """卡牌目录里的全部卡名(用于甄别牌名条上的乱码)。"""
    global _KNOWN_NAMES
    if _KNOWN_NAMES is None:
        catalogs = wa.load_catalogs()
        _KNOWN_NAMES = {
            normalize(str(item.get("name", "")))
            for items in catalogs.values()
            for item in items
        }
    return _KNOWN_NAMES


def _is_card_name(text: str) -> bool:
    name = re.sub(r"[^一-鿿]", "", text)
    return bool(name) and normalize(name) in _known_names()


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
    return region_center(region_at(config, "shop", "expand_button"))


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


def shop_open(frame: Frame) -> bool | None:
    """商店是否展开。2026-11-30 用户规则:看**右侧中部圆形刷新按钮**--
    展开时存在、折叠时不存在,这是最可靠的判据。"""
    cached = getattr(frame, "shop_is_open", None)
    if cached is not None:
        return bool(cached)
    def publish(opened):
        frame.shop_is_open=bool(opened)
        if getattr(frame,"view",None) is not None:
            action_regions.publish_scene(frame,_auction_config(),shop_visible=bool(opened))
        return bool(opened)
    # 2026-12-06 状态模板直接给出“商店展开/折叠”，不再跑 OCR。
    rule_shop = getattr(frame, "rule_shop_open", None)
    if rule_shop is not None and getattr(frame, "rule_state", None) in (
        STATE_PREP,
        STATE_BATTLE,
    ):
        return publish(rule_shop)
    if getattr(frame,"visual_vote",{}).get("direct_hud_phase") is True:
        # The direct HUD reader owns the phase. Unknown shop is a missing field,
        # not a closed shop and not a trigger for legacy OCR.
        return None
    # 主判据:右侧中部刷新按钮的"免费刷新"字(用户 2026-11-30 规则:
    # 展开时刷新按钮在、折叠时不在;文字比找圆稳)。
    if _shop_page_visible(frame.view):
        return publish(True)
    # 可见控件都没命中时，用牌名作一次独立的布局佐证。
    opened = sum(1 for entry in shop_entries(frame) if _is_card_name(entry["text"])) >= 2
    return publish(opened)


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
        compact = normalize(cleaned)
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



@dataclass(frozen=True)
class BoardFrameData:
    """棋盘这一帧的读数；不从上一帧补能量、等级或可操作坐标。"""

    phase: str
    round_number: int | None
    bench_cards: tuple[dict[str, Any], ...]
    bench_readable: bool
    shop_open: bool | None
    shop_cards: tuple[dict[str, Any], ...]
    shop_locked: bool | None
    energy: int | None
    level: int | None
    upgrade: dict | None = None


def frame_energy(frame, config):
    if not hasattr(frame, "_board_energy"):
        frame._board_energy = wa.read_energy(frame.view, config)
    return frame._board_energy


def frame_shop_lock(frame, config):
    if not hasattr(frame, "_board_shop_lock"):
        frame._board_shop_lock = wa.read_shop_lock(frame.view, config) if shop_open(frame) else None
    return frame._board_shop_lock


def frame_shop_cards(frame, slots):
    if not hasattr(frame, "shop_cards") or frame.shop_cards is None:
        frame.shop_cards = recognize_shop_cards(frame.view, slots) if shop_open(frame) else []
    return frame.shop_cards


def frame_free_refresh(frame, config):
    if not hasattr(frame, "_board_free_refresh"):
        frame._board_free_refresh = (read_free_refresh(frame.view, config)
                                     if shop_open(frame) else None)
    return frame._board_free_refresh


def frame_shop_price(frame, config, slot):
    prices = getattr(frame, "_board_shop_prices", None)
    if prices is None:
        prices = frame._board_shop_prices = {}
    if slot not in prices:
        prices[slot] = wa.read_shop_price(frame.view, config, slot) if shop_open(frame) else None
    return prices[slot]


def frame_player_level(frame, config, opened):
    if opened:
        level = read_shop_odds(frame.view)
        if level is not None:
            return level
    view = frame.view
    x, y, w, h = wa.player_region(config, "upgrade", view)["xywh"]
    crop = view.crop((int(view.width*x), int(view.height*y),
                      int(view.width*(x+w)), int(view.height*(y+h))))
    rows = wa.read_visible_texts({"upgrade": crop}, cjk_only=False, dedupe=True)["upgrade"]
    text = "".join(normalize(text) for text, _, _ in rows)
    match = re.search(r"升级到(\d+)级", text)
    if match and 2 <= int(match.group(1)) <= 10:
        return int(match.group(1)) - 1
    return None


def frame_refresh_template(frame):
    if not hasattr(frame, "_refresh_template_result"):
        try:
            from fast_refresh import match_refresh_fast
            frame._refresh_template_result = match_refresh_fast(frame.view)
        except (ImportError, OSError, ValueError, AttributeError):
            frame._refresh_template_result = None
    return frame._refresh_template_result


def _log_ali_board_frame(frame, observed):
    from wanxiangqi.ali_image_replay import format_observation
    raw_bench = getattr(frame, "_board_bench_cards", observed.bench_cards)
    refresh = {}
    if observed.shop_open:
        ref = frame_refresh_template(frame)
        if ref is not None:
            kind = ref.kind
            refresh = {"kind":kind,"remaining":ref.count if kind != "paid" else None,
                       "cost_energy":ref.count if kind == "paid" else None}
        count = getattr(frame, "_board_free_refresh", None)
        if not refresh.get("kind") and type(count) is int and count > 0:
            refresh = {"kind":"count_only","remaining":count}
    observed_dict = {
        "state":{"phase":observed.phase,"round":observed.round_number},
        "shop":{"state":"open" if observed.shop_open is True else "closed" if observed.shop_open is False else "unconfirmed","refresh":refresh,"slots":[
                    {"slot":r.get("slot"),"state":"card_back" if r.get("kind") == "牌背" else None,
                     "name":r.get("match_name") or r.get("name")} for r in observed.shop_cards]},
        "bench":{"slot_count":len(raw_bench) if observed.bench_readable else None,"slots":[
                    {"slot":i,"name":None if c.get("target_stale") else _display_name(c)}
                    for i,c in enumerate(raw_bench,1)]},
        "energy":observed.energy,"level":observed.level,
    }
    print(format_observation(observed_dict, "策略"),flush=True)


def read_board_frame(frame, config, slots=None, *, stabilize_bench=True, fast_level=None, fast_upgrade=None,
                     fast_energy=None, resolve_bench=None):
    """识别层一次发布整帧棋盘数据；所有策略分支共用同一个结果。"""
    cached = getattr(frame, "board_data", None)
    if cached is not None:
        if lineups.ali_mode:
            _log_ali_board_frame(frame, cached)
        return cached
    opened = shop_open(frame)
    if stabilize_bench:
        bench = bench_cards(frame, config)
        readable = getattr(frame, "_board_bench_readable", True)
    else:
        # 单张离线查询不修改主循环的跨帧稳定器。
        raw = _bench_cards_from_pipeline(frame)
        bench, readable = raw or [], raw is not None
        if getattr(frame,"_ali_worker_owned",False):
            if readable and resolve_bench is not None:
                frame._ali_targetless_cards=resolve_bench(frame,bench)
            frame._board_bench_cards = action_regions.publish_cards(frame,"bench",bench)
            frame._board_bench_readable = readable
    if slots is None:
        slots = region_at(config, "shop", "card_slots")
    if fast_energy is not None and getattr(frame,"_board_energy",None) is None:
        try:
            template_energy=fast_energy(frame.view)
        except (OSError,ValueError,RuntimeError):
            template_energy=None
        if type(template_energy) is int and 0<=template_energy<=999:
            # Zero is a valid, proven balance, not a missed reading.
            frame._board_energy=template_energy
    energy = frame_energy(frame, config)
    frame.board_data = BoardFrameData(
        phase=getattr(frame, "state", "未识别"), round_number=getattr(frame, "round", None),
        bench_cards=tuple(card for card in bench if not card.get("target_stale")),
        bench_readable=readable, shop_open=opened, shop_cards=tuple(frame_shop_cards(frame, slots)),
        shop_locked=frame_shop_lock(frame, config), energy=energy,
        level=fast_level(frame.view) if fast_level is not None else frame_player_level(frame, config, opened),
        upgrade=fast_upgrade(frame.view,energy) if fast_upgrade is not None else None,
    )
    if lineups.ali_mode:
        _log_ali_board_frame(frame, frame.board_data)
    return frame.board_data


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


class _CaptureRetry:
    """Back off only after a failed capture; a healthy loop never sleeps here."""
    def __init__(self):
        self.failures = 0
        self.since = 0.0
        self.last_log = 0.0

    def failed(self, exc, *, single=False):
        now = time.monotonic()
        self.failures += 1
        if self.failures == 1:
            self.since = now
        if single or self.failures == 1 or now - self.last_log >= 15:
            print(f"截图失败（连续 {self.failures} 次）：{exc}", flush=True)
            self.last_log = now
        if not single:
            time.sleep(min(4.0, 0.25 * 2 ** min(self.failures - 1, 4)))

    def recovered(self):
        if self.failures:
            print(f"截图恢复：此前连续失败 {self.failures} 次，"
                  f"用时 {time.monotonic() - self.since:.1f} 秒", flush=True)
            self.failures = 0


def _time_player_action(function):
    """记录策略封装动作的端到端耗时（含动作后的截图核验）。"""
    @wraps(function)
    def wrapped(self, frame, *args, **kwargs):
        label = str(
            kwargs.get("label")
            or (args[1] if len(args) > 1 else function.__name__)
        )
        with timing.trace_action(label,execute=self.execute,frame=frame,kind=function.__name__) as trace:
            return trace.result(function(self,frame,*args,**kwargs))
    return wrapped


class Player:
    def __init__(
        self, execute: bool, level: int, fixed_level: bool = False
    ) -> None:
        self._ali_counted_purchases: set[float] = set()
        self._ali_shop_claims = {}
        self._ali_two_book_purchases = {hero:set() for hero in ali.SHOP_LEVEL_GOALS[2]}
        self._ali_three_book_purchases = {hero:set() for hero in ali.SHOP_LEVEL_GOALS[3]}
        self._ali_carry_purchases = set()
        self._ali_yuanfang_used = set()
        self._ali_maple_targets: set[str] = set()
        self._ali_carry_swap = False
        self._ali_swap_cleanup_attempted = set()
        self._ali_field_sale = None
        self._ali_sale_failed_round = {}
        self._ali_bench_swap = None
        self._ali_bench_swap_round = None
        self._ali_carry_move = None
        self._ali_carry_move_round = None
        self._ali_coin_pending = None
        self._ali_special_pending = None
        self._ali_special_blocked = set()
        self._ali_fusion_pending = None
        self._ali_upgrade_sent = None
        self._ali_core_search = None
        self._ali_core_buy = None
        self._ali_opener_bought = False
        # On a takeover the user wants unknown purchase counts to begin at
        # zero once, then follow the ordinary per-match caps.
        self._ali_count_known = True
        self._ali_maple_history_known = not execute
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
        self._shop_toggle_pending = None
        # 最近一次看到匹配/结算/开局流程画面的时刻:认不出的帧在这个窗口内
        # 按过场只等不点(见 TRANSITION_FLOW_LABELS)。
        # 这一局场上的棋盘状态:开局清空,每回合开战前按画面更新等级。
        self.board = BoardState()
        self._shop_ready_round = None  # 已发送准备动作，停止本回合购物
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
        self._refresh_previous_names: dict[int, str] = {}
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
        self._fast_energy_ceiling: tuple[int, int] | None = None
        self._ali_refresh_balance: tuple[int, int] | None = None
        self._recent_verified_buys: dict[str, tuple[float, float]] = {}
        # 拖到英雄身上用掉的锦囊:防"假成功"(拖拽瞬间备战席漏读被报成
        # 已使用、牌其实还在),下一帧顺路看它有没有真消失,还在就封 60 秒。
        # 2026-11-30 12:20 bug1 修复:同名牌残影会持续触发 watch_used 的
        # "假成功"判定,导致同一张牌被反复重试(12:00:12~12:00:17 简易协作
        # 9 次死循环、11:16~11:17 梦魇 15 次死循环、09:42 前浪的荣光 20+ 次)。
        # 改成队列 + 每回合每张牌最多用 2 次(effect_use_tries)。
        self.watch_used: list[tuple[str, float, int | None]] = []
        # 每回合每张锦囊/效果牌已经试用过几次:(牌名) -> (回合, 次数)。
        # 同一张牌每回合最多用 EFFECT_USE_TRIES_PER_ROUND 次,超过就封到
        # 回合结束--OCR 残影/假成功导致的死循环到此为止。
        self.effect_use_tries: dict[str, tuple[int, int]] = {}
        # Ali 指定目标效果牌的回执异步核对，只阻止未消耗的同名牌重复发送。
        self._ali_effect_pending: dict[str, tuple[int, float, int]] = {}
        self._ali_effect_failed_round: dict[str, int] = {}
        # 刚拖上场的英雄:只在棋盘已上阵人数增加后确认成功。
        # (英雄, 目标格) -> (拖前血条数, 拖拽时刻, 原棋盘记录,
        #                    备战席快照, 拖前已上阵人数)。失败时恢复原记录。
        # 同名两张(合成升星)各拖一次,键带格子才不会互相覆盖核对
        # (2026-11-30 用户规则"两张阿轲先用左侧的"连着上阵后出现)。
        self._ali_deploy_source = {}
        self.watch_deploy: dict[
            tuple[str, tuple[int, int] | None],
            tuple[int, float, tuple | None, tuple | None, int | None],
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
        # 上阵候选格的当前尝试序号；失败时只推进到下一个配置位置，不重扫棋盘。
        self.deploy_position_attempts: dict[str, tuple[int, int]] = {}
        self.deploy_position_sequences: dict[
            str, tuple[int, list[tuple[int, int]]]
        ] = {}
        self.deploy_position_skipped_rounds: set[tuple[int, str]] = set()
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
        self.auction_seen_slots: set[int] = set()
        self.auction_probe_at: dict[int, float] = {}
        # 抬价(没有必拿英雄的场次)当前在跟的卡名:出到 2 能量后盯着它,
        # 被超价就换下一个目标(2026-11-29 用户要求的"抬价算法")。
        self.auction_raise_active: str | None = None
        self._auction_target = None
        self.last_action = 0.0
        # 读"升级"按钮要走 OCR,两秒看一次就够,不然每帧都多花一次识别。
        self.upgrade_checked_at = 0.0
        # 未识别画面上能点的东西按顺序换着试:同一屏上第一个点了没反应
        # (比如左上角那个 X 只是装饰),下一次就换下一个。
        self.unknown_screen_key: bytes | None = None
        self.unknown_tries = 0
        # 连续未识别帧计数:第 1 帧只等,第 2 帧仍认不出才走兜底动作。
        # 上一次点过的局外/对局准备画面(名字, 时间),防止同一按钮连点两下。
        self.outside_last: tuple[str, str, np.ndarray] | None = None
        self._outside_replay_attempts = 0
        self._outside_replay_stamp = 0.0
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
        timing.note_wait(text)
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
        target_bbox=None,
        exact_center: bool = False,
    ) -> bool:
        """Click only on the current unused recognition frame."""
        in_pair = (label.startswith("购买 ") and frame_guard.shop_pair_allows(
                   frame.view,label.removeprefix("购买 "),target_bbox))
        if (self.execute and getattr(getattr(frame,"view",None),"_wxq_consumed_frame",False)
                and not in_pair):
            self.talk("帧验证取消：该识别帧已用，下一帧重新决策")
            return False
        now = time.time()
        key = self._action_key(frame, label)
        if in_pair:
            key += (target_bbox,)  # Same hero at another slot is a distinct purchase.
        refresh_stamp = getattr(frame,"capture_stamp",None)
        fresh_refresh = (lineups.ali_mode and label=="刷新商店"
                         and getattr(frame,"_ali_refresh_eligible",False)
                         and type(refresh_stamp) in (int,float)
                         and refresh_stamp > getattr(self,"_ali_last_refresh_stamp",float("-inf")))
        if (not fresh_refresh
            and self._last_click_key == key
            and now - self._last_click_at < REPEAT_ACTION_SECONDS
        ):
            self.talk(
                f"提示:{label} 连续第二次执行同一动作,先跳过,检查其他动作"
            )
            return False

        # point 是归一化坐标（0~1），不能用 .0f：会打印成“点击(1,0)”，
        # 看起来像点到了屏幕左上角。
        point_str = f"点击({point[0]:.3f},{point[1]:.3f})"
        target_bbox = target_bbox or action_regions.button(frame, point, label, self.config)
        def dispatch():
            options = {"verify_shop_name":False} if lineups.ali_mode and label.startswith("购买 ") else {}
            act.click(frame.rect, point, label, execute=self.execute, owner=self.owner,
                      frame=frame,target_bbox=target_bbox,exact_center=exact_center,**options)
            self._last_click_key, self._last_click_at = key, now
            if fresh_refresh:
                self._ali_last_refresh_stamp = refresh_stamp
        if not verify:
            try:
                dispatch()
            except frame_guard.ActionCancelled as exc:
                self.talk(str(exc))
                return False
            if self.execute:
                wa.log_action_verified(label, point_str, '', True, '执行(下一帧核对)')
            return True

        # 2026-12-03 增强日志:记录点击操作+状态变化+成功/失败
        before = wa.capture_state_snapshot(frame.view, self.config)
        try:
            dispatch()
        except frame_guard.ActionCancelled as exc:
            self.talk(str(exc))
            return False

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
        if self.execute:
            if action in {"blank", "blank_esc_first"}:
                try:
                    return wa.dismiss_overlay(frame, self.owner)
                except RuntimeError as exc:
                    self.talk(f"跳过:{exc}")
                    return False
            point=None
            if action=="ready":
                point=getattr(frame,"ready_touch_point",None)
            elif action=="toggle_shop" and label in {"展开商店","收起商店"}:
                opened = shop_open(frame)
                if opened != (label == "收起商店"):
                    return False
                target = action_regions.shop_toggle_target(
                    frame, self.config, opened=opened, ali_mode=lineups.ali_mode)
                if target is None:
                    if lineups.ali_mode and not self._blocked("商店按钮未确认"):
                        self._block("商店按钮未确认", 2.0)
                        self.talk(f"阿离：{label}未发出，本帧备战状态或能量按钮未确认")
                    return False
                return self.click(frame, target["point"], label, verify=verify,
                                  target_bbox=target["bbox"])
            elif action=="upgrade":
                region=wa.player_region(self.config,"upgrade_button",frame.view)
                return self.click(frame,region_center(region),label,verify=verify,
                                  target_bbox=frame_guard.from_xywh(region["xywh"]))
            elif action=="refresh_shop":
                point=wa.refresh_center(self.config)
            elif action=="lock_shop":
                point=wa.shop_lock_center(self.config)
            if point is None:
                self.talk(f"帧验证取消：{label} 没有可校验的动作对象")
                return False
            return self.click(frame,point,label,verify=verify)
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
                     'blank': 'ESC+空格', 'blank_esc_first': 'ESC+空格',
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
        return region_at(self.config, "shop", "card_slots")

    def begin_refresh(self, frame: Frame) -> None:
        """点刷新前记下四张牌的卡图指纹:新牌摆好之前不拿画面做决定。"""
        self.refresh_pending = True
        self.refresh_at = time.time()
        self.refresh_before = art.row_signature(frame.view, self.shop_slots())
        self._refresh_previous_names = {
            int(card["slot"]): str(card["match_name"])
            for card in (getattr(frame,"shop_cards",None) or [])
            if card.get("slot") and card.get("match_name")
        }
        self.refresh_prev = None

    def _buy_verified_target_during_refresh(self, frame, must):
        """A freshly recognized must-buy slot need not wait for unrelated slots."""
        current=self.refresh_prev  # computed by shop_settled on this exact frame
        old=self.refresh_before
        if (not self.refresh_pending or old is None or current is None
                or old.shape != current.shape):
            return False
        for card in getattr(frame,"shop_cards",None) or []:
            name=str(card.get("name") or "")
            slot=int(card.get("slot") or 0)
            previous=self._refresh_previous_names.get(slot)
            if (name not in must or name != card.get("match_name")
                    or name == previous or not 1 <= slot <= len(current)
                    or float(card.get("score") or 0) < .72
                    or action_regions.card_bounds(card) is None
                    or art.signature_distance(old[slot-1],current[slot-1]) <= REFRESH_SETTLE_DISTANCE):
                continue
            price, energy=self.shop_price(frame,card),self.energy_now(frame)
            if price is None or energy is None or energy < price:
                return False
            self.talk(f"刷新后目标牌位已确认：{name}（牌位 {slot}），不等其他牌位")
            if self.buy(frame,slot,name,price,energy):
                self.refresh_pending=False
                self.refresh_before=None
                self.refresh_prev=None
                self._refresh_previous_names.clear()
                return True
            return False  # caller still yields; no cascading actions on rejected frame
        return False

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
                settled = (any(h.get("match_name") and float(h.get("score") or 0)>=ali.SHOP_ACCEPT_SCORE
                               for h in heroes) if lineups.ali_mode else art.shop_reading_reliable(heroes))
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
            self._ali_refresh_balance = None
            return True
        return False

    # -- 对局准备 / 局外 ---------------------------------------------------
    def _check_round_info(self, frame: Frame) -> None:
        """直接使用当前帧回合号，避免快捷键打开面板后仍读取旧画面。"""
        if self._round_info_checked:
            return
        current = getattr(frame, "round", None) or read_round(frame.view)
        self._round_info_checked = current is not None
        prev_round = self.rounds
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

    def start_match(self) -> None:
        """新开一局(从局外点"开始游戏"/"再来一局"回来):清掉上一局的临时状态。"""
        if self.execute:
            wa.start_match_journal()
        self.lock_round = self.hold_target = None
        self._ali_counted_purchases = set()
        self._ali_shop_claims.clear()
        self._ali_carry_purchases.clear()
        for book in (self._ali_two_book_purchases,self._ali_three_book_purchases):
            for purchases in book.values():
                purchases.clear()
        self._ali_yuanfang_used = set()
        self._ali_maple_targets.clear()
        self._ali_carry_swap = False
        self._ali_swap_cleanup_attempted = set()
        self._ali_field_sale = None
        self._ali_sale_failed_round = {}
        self._ali_bench_swap = None
        self._ali_bench_swap_round = None
        self._ali_carry_move = None
        self._ali_carry_move_round = None
        self._ali_coin_pending = None
        self._ali_special_pending = None
        self._ali_special_blocked.clear()
        self._ali_fusion_pending = None
        self._ali_upgrade_sent = None
        self._ali_core_search = None
        self._ali_core_buy = None
        self._ali_opener_bought = False
        self._ali_count_known = True
        self._ali_maple_history_known = True
        self._ali_opening = None
        self._ali_after_battle = None
        self.pending_upgrade = None
        self._round_info_checked = False
        self._round_info_shown = False
        # rounds 置 0,下一次读"第N回合"时重新计数;等级回 1,
        # 之后由商店概率条和核实过的升级重新推进(否则上一局的等级会带进新局)。
        lineups.reset()
        frame_guard.clear_rejection_history()
        frame_guard.reset_match_failures()
        self._effect_followup = None
        self._lineup_probe_at = 0.0
        self._lineup_bans_confirmed = False
        self._lineup_board_probes = 0
        self._ali_heluo_banned = False
        self.rounds = 0
        if not self.fixed_level:
            self.level = 1
        # 上一局到过 4 级时,这个值会留着;不清掉新局会误触发"四级后清场"。
        self._field_clean_level = 0
        self.hinted.clear()
        self.unsellable.clear()
        self.pending_sales.clear()
        self._priority_pending = None
        self._overlay_retry = None
        self._equipment_failed_round = {}
        self.pending_sale_tries.clear()
        self.stuck.clear()
        self.auction_skip.clear()
        self.auction_bids.clear()
        self.auction_seen_slots.clear()
        self.auction_probe_at.clear()
        self.auction_nobutton.clear()
        self._shop_toggle_pending = None
        self.auction_raise_active = None
        self._auction_target = None
        # None 表示还没报过:第一帧(哪怕牌面是空的)也要写一行,之后才去重。
        self.auction_listing: str | None = None
        self.auction_skipped: str | None = None
        self.talent_selected_at = 0.0
        self._talent_space_until = 0.0
        self.talent_screen_since = 0.0
        self.refresh_pending = False
        self.refresh_at = 0.0
        self.refresh_before = None
        self.refresh_prev = None
        self._refresh_previous_names.clear()
        self.watch_deploy.clear()
        self._ali_deploy_source.clear()
        self.deploy_tries.clear()
        self.deploy_last_drag.clear()
        self.pending_buys.clear()
        self._fast_energy_ceiling = None
        self._ali_refresh_balance = None
        self._recent_verified_buys.clear()
        # 2026-11-30 12:20 bug1:锦囊使用队列/计数也随新局清空。
        self.watch_used.clear()
        self.effect_use_tries.clear()
        self._ali_effect_pending.clear()
        self._ali_effect_failed_round.clear()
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
        self._shop_ready_round = None  # 已发送准备动作，停止本回合购物
        self.shop_folded_state = ""  # 2026-11-30 商店展开/折叠状态分量
        self.unknown_screen_key = None
        self.unknown_tries = 0
        self.outside_last = None
        self._outside_replay_attempts = 0
        self._outside_replay_stamp = 0.0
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
        # Do not throw away immutable reference banks just warmed before queue.
        wa.release_match_memory(keep_reference_templates=True)
        self.talk("清理:已释放跨局 OCR 和画面缓存，保留预热模板（文件不动）")

    def observe_lineup_ban(self, frame: Frame, label: str) -> None:
        if lineups.ali_mode or lineups.active():
            return
        pregame = label in {"对局准备·角色选择", "对局准备·等待开局"}
        first_round = (frame.state == STATE_PREP and getattr(frame, "round", None) == 1
                       and getattr(self, "_lineup_board_probes", 0) < 4)
        if not pregame and not first_round:
            return
        now = time.monotonic()
        if now < getattr(self, "_lineup_probe_at", 0):
            return
        self._lineup_probe_at = now + .40
        if first_round:
            self._lineup_board_probes = getattr(self, "_lineup_board_probes", 0) + 1
        try:
            factions = lineups.read_bans(frame.view, wa.read_visible_texts, board=first_round)
            if factions and pregame:
                self._lineup_bans_confirmed = True
            if lineups.apply(factions):
                backup = lineups.configuration()
                self.talk(f"本局禁用{backup['触发禁用']}，切换到「{backup['名称']}」："
                          + "、".join(must_heroes()))
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            self.talk(f"本局禁用阵容读取失败，保留主阵容：{exc}")

    def overlay_attempt(self, frame: Frame, group: str) -> bool:
        """局部画面未变时最多关两次，背景倒计时不重置次数。"""
        stamp = time.monotonic()
        im = frame.view
        w,h = im.size
        box = {"left_detail":(.205,.24,.40,.66), "upper_five_cards":(.08,.17,.90,.40),
               "opening_lineup":(.01,.015,.32,.76),
               "hero_inspect":(.040,.04,.22,.40)
              }.get(group,(.20,.20,.82,.70))
        sig = np.asarray(im.crop(tuple(int(d) for d in
                         (w*box[0],h*box[1],w*box[2],h*box[3]))).convert("L")
                         .resize((24,20)),dtype=np.int16)
        old = getattr(self, "_overlay_retry", None)
        attempt = (old[2] if old and old[0] == group and stamp-old[3] < 8
                   and np.mean(np.abs(old[1]-sig)) < 14 else 0)
        self._overlay_retry = (group,sig,attempt+1,stamp)
        if attempt == 2 and self.execute:
            self.talk("弹窗关闭两次无效，停止重复点击并保存画面")
            wa.save_new_screen(im, "弹窗关闭未生效")
        return attempt < 2

    def wait_for_manual_chessmaster(self, frame: Frame, entry) -> bool:
        """可点配置的棋手；不自动确定，未知/加载帧也不走点击兜底。"""
        name = str((getattr(frame, "screen", None) or {}).get("name") or "")
        rule = getattr(frame, "rule", None)
        phase = getattr(rule, "label", None)
        role = name in {"对局准备·角色选择", "对局准备·等待开局"} or (
            phase == state_rules.PREGAME_CHARACTER_CHOICE
        )
        waiting = getattr(self, "_manual_chessmaster_wait", False)
        if not role and not waiting and (
            frame.state in {"未识别", STATE_PREGAME} or name == "局外·启动页"
        ):
            role = "选择棋手" in re.sub(r"\s+", "", _top_title_text(frame.view))
        if role:
            if not waiting:
                self._manual_chessmaster_wait = True
                if not entry.active:
                    self.start_match()
                    entry.active = True
                    entry.armed = False
                self._preferred_chessmaster_sent = None
                self._preferred_chessmaster_probe_at = 0.0
            self.observe_lineup_ban(frame, name if name == "对局准备·等待开局" else "对局准备·角色选择")
            # 保留倒计时与「确定」手动控制，仅点阵容指定的棋手头像。
            # 先确认禁用再选棋手，不能把横幅尚未出现当成主阵容已确认。
            if (name != "对局准备·等待开局" and hasattr(frame, "view")
                    and (lineups.ali_mode or getattr(self, "_lineup_bans_confirmed", False))):
                self._select_configured_chessmaster(frame)
            return True
        if not waiting:
            return False
        vote = getattr(frame, "visual_vote", {}) or {}
        in_game = frame.state in {STATE_PREP, STATE_BATTLE, STATE_TALENT} and (
            getattr(frame, "round", None) is not None
            or vote.get("prep_controls_verified")
            or vote.get("board_context", {}).get("confirmed")
            or (lineups.ali_mode and scene_bridge.ali_prep_action_phase(frame))
        )
        screen = getattr(frame, "screen", None) or {}
        # Opening recommendation can cover the board before any round/HUD
        # can be read. This overlay already passed three localized checks.
        # Release the chessmaster hold so normal foreground routing can close it.
        opening_lineup = name == "局内·阵容预选" and screen.get("click") is not None
        back_in_lobby = name == "局外·大厅" and getattr(rule, "start_point", None) is not None
        if in_game or opening_lineup or back_in_lobby:
            self._manual_chessmaster_wait = False
            return False
        return True

    def handle_opening_lineup(self, frame: Frame) -> bool:
        screen = getattr(frame, "screen", None) or {}
        if screen.get("name") != "局内·阵容预选" or screen.get("click") is None:
            return False
        self._manual_chessmaster_wait = False
        if not self._blocked("开局阵容侧栏关闭"):
            if self.overlay_attempt(frame, "opening_lineup"):
                self._block("开局阵容侧栏关闭", .85)
                self.click(frame, screen["click"], "关闭阵容预选面板", verify=False)
        return True

    def _select_configured_chessmaster(self, frame: Frame) -> bool:
        now = time.monotonic()
        if now < getattr(self, "_preferred_chessmaster_probe_at", 0.0):
            return False
        self._preferred_chessmaster_probe_at = now + .60
        try:
            wanted = lineups.wanted_chessmaster()
            if not wanted or wanted == getattr(self, "_preferred_chessmaster_sent", None):
                return False
            point = lineups.chessmaster_point(frame.view, wanted, wa.read_visible_texts)
        except (OSError, ValueError, KeyError, AttributeError, RuntimeError):
            return False
        if point is None:
            return False
        sent = self.click(frame, point, f"选中棋手 {wanted}", verify=False,
                          target_bbox=getattr(point,"bbox",None))
        if sent:
            self._preferred_chessmaster_sent = wanted
            self.talk(f"已点选阵容指定棋手：{wanted}；不自动确认")
        return sent

    def _wait_for_queue_preheat(self, screen):
        if not self.execute or screen.get("label") not in {"开始匹配", "再来一局"}:
            return False
        if not _BENCH_PREHEAT.is_set():
            self.hinted.discard("匹配前预热")
            return False
        if "匹配前预热" not in self.hinted:
            self.hinted.add("匹配前预热")
            self.talk("匹配前预热：模板准备好再开始匹配")
        return True

    def outside_step(self, frame: Frame) -> None:
        screen = frame.screen or {}
        name = str(screen.get("name") or frame.state)
        if self.outside_last is not None and self.outside_last[0] != name:
            self.outside_last = None
        if name != "局外·匹配中":
            self._match_start_stamp = None
        if self._wait_for_queue_preheat(screen):
            return
        if name in {"对局准备·角色选择", "对局准备·等待开局"}:
            return  # 防止其他调用方直接发送旧版的确定动作
        overlay_group={"局内·英雄资料侧栏":"hero_inspect",
                       "局内·左侧天赋详情":"left_detail",
                       "局内·人口提升详情":"left_detail",
                       "局内·顶部五卡预览":"upper_five_cards"}.get(name)
        click = screen.get("click")
        bbox = screen.get("action_bbox")
        if click is None and not screen.get("text_click"):
            if name == "局外·翻牌" and not self._blocked("翻牌无按钮留图"):
                # A recognized but non-actionable reward screen used to wait
                # silently for hours without saving the frame that failed.
                self._block("翻牌无按钮留图", 60.0)
                self.talk("翻牌页未定位下一步：保留原图，下帧继续识别")
                try:
                    wa.save_new_screen(frame.view, "翻牌无按钮")
                except OSError:
                    pass
            return  # 加载、等待匹配等纯等待页没有动作目标。
        bbox = frame_guard.xyxy(bbox)
        if click is None or not bbox or not frame_guard.contains(bbox, click):
            if not self._blocked("局外边界提醒"):
                self._block("局外边界提醒", 3.0)  # 只限日志，不限下一帧识别。
                self.talk(f"{name}:没有已识别的完整按钮范围，等下一帧")
            return
        label = str(screen.get("label") or name)
        replay_confirmed = (getattr(getattr(frame,"rule",None),"replay_point",None) is not None
                            or screen.get("text_button_located",False))
        if name=="局外·名次一览" and label=="再来一局" and not replay_confirmed:
            return  # Ranking list animation: no blind click at the historical position.
        replay = (name == "局外·名次一览" and label == "再来一局" and replay_confirmed)
        if replay:
            attempts = getattr(self,"_outside_replay_attempts",0)
            if attempts and time.monotonic()-getattr(self,"_outside_replay_stamp",0.0)<2.5:
                return
            if attempts >= 3:
                if not self._blocked("再来一局三次失败"):
                    self._block("再来一局三次失败",15.0)
                    self.talk("再来一局仍未切换：停止重复点击，等待游戏恢复")
                return
            if attempts == 2:
                home = getattr(getattr(frame,"rule",None),"replay_home_point",None)
                if home is not None and getattr(home,"bbox",None):
                    click,bbox,label=home,home.bbox,"返回大厅"
                    self.talk("再来一局两次未切换：改点已识别的返回大厅")
        elif name not in {"局外·名次一览","局外·结算加载中"}:
            self._outside_replay_attempts=0
            self._outside_replay_stamp=0.0
        # Ranking recognition is not proof that the game's click was accepted.
        # Retry only while another freshly confirmed rank-3 exit is visible.
        third_exit = (name == "局外·第三名结算" and label == "现在退出"
                      and screen.get("rank") == "第3名")
        if third_exit:
            third_attempts = getattr(self, "_third_exit_attempts", 0)
            if third_attempts and time.monotonic()-getattr(self, "_third_exit_stamp", 0.0)<2.5:
                return
            if third_attempts >= 3:
                if not self._blocked("第三名退出三次未切换"):
                    self._block("第三名退出三次未切换", 15.0)
                    self.talk("第三名结算仍未切换：已尝试三次，等待游戏恢复")
                return
            if third_attempts:
                self.talk(f"第三名结算仍可见：重新点击现在退出（第{third_attempts+1}次）")
        else:
            self._third_exit_attempts=0
            self._third_exit_stamp=0.0
        # A sent click does not establish that matchmaking actually started.
        # Fresh, positively matched Start text permits a throttled retry; the
        # distinct Waiting screen has no action and must never be clicked.
        start_match = (name == "局外·匹配中" and label == "开始匹配"
                       and getattr(getattr(frame, "rule", None), "label", None) == "局外-开始匹配"
                       and getattr(getattr(frame, "rule", None), "match_start_point", None) is not None)
        if start_match:
            stamp = getattr(self, "_match_start_stamp", None)
            if stamp is not None and time.monotonic() - stamp < 2.5:
                return
            if stamp is not None:
                self.talk("仍识别到开始匹配：重新点击（尚未进入正在匹配）")
        pixels = frame_guard.pixel_box(frame.view.size, bbox)
        patch = np.asarray(frame.view.crop(pixels).convert("L").resize((32, 16)), dtype=np.int16)
        # 只对真正发过、视觉上仍是同一个按钮的连续帧去重。
        if self.outside_last is not None:
            old_name, old_label, old_patch = self.outside_last
            if not replay and not third_exit and not start_match and (old_name, old_label) == (name, label) and np.abs(old_patch - patch).mean() <= 4:
                return
        if screen.get("record_ranking") and not (third_exit and third_attempts):
            ranking = screen.get("rank") or read_ranking(frame.view)
            # "RANKING(没读出名次)"只是认出了这一屏,不是名次,不写进记录。
            known = ranking if (ranking or "").startswith("第") else "名次未读出"
            self.talk(f"结算画面:{known}")
            if self.execute:
                wa.record_command(
                    f"-- 对局结束:{known}(点「立即结算/现在退出」)--"
                )
        retry_before=getattr(self,"_overlay_retry",None)
        if overlay_group and not self.overlay_attempt(frame,overlay_group):
            return
        try:
            sent = act.click(
                frame.rect, click, label,
                execute=self.execute, owner=self.owner,
                detail=str(screen.get("detail") or ""),
                frame=frame,target_bbox=bbox,
                context_boxes=screen.get("context_boxes",()),
            )
        except frame_guard.ActionCancelled:
            if overlay_group:
                self._overlay_retry=retry_before
            raise
        if sent:
            self.outside_last = (name, label, patch)
            if start_match:
                self._match_start_stamp=time.monotonic()
            if replay:
                self._outside_replay_attempts=attempts+1
                self._outside_replay_stamp=time.monotonic()
            if third_exit:
                self._third_exit_attempts=third_attempts+1
                self._third_exit_stamp=time.monotonic()

    # -- 棋盘状态 ---------------------------------------------------------
    def hero_info(self, name: str) -> tuple[int, str]:
        """英雄目录里的 (品阶, 阵营);查不到是 (0, "")。

        2026-11-30:返回的是**品阶**(1~5阶),不是购买费用。英雄购买
        费用统一是 3 能量,与品阶无关(用户确认)。"""
        item = s2_catalog.hero_card(name)
        return (int(item.get("quality") or 0), str(item.get("faction") or "")) if item else (0, "")

    def _is_catalog_hero(self, name: str) -> bool:
        return s2_catalog.hero_card(name) is not None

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
        cells = region_at(self.config, "battlefield", "cells")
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
        # Only deployment uses the tighter central 10%; other effects retain their defaults.
        return cell, wa.cell_random_point(
            self.config, *cell, rng=self.board.rng, area=.10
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

    def _deploy_position_skipped(self, hero: str) -> bool:
        return (self.rounds, hero) in self.deploy_position_skipped_rounds

    def _next_deploy_cell(
        self, hero: str, preferred: tuple[int, int] | None = None
    ) -> tuple[int, int] | None:
        """选择当前候选格；只读内存棋盘记录，不额外识别画面。"""
        if self._deploy_position_skipped(hero):
            return None
        candidates = deploy_position_candidates(hero, preferred)
        if not candidates:
            rows, columns = self.battlefield_shape()
            fallback = self.board.free_cell(
                rows, columns, self.reserved_cells()
            )
            if fallback is not None:
                candidates = deploy_position_candidates(hero, fallback)
        if not candidates:
            self.deploy_position_skipped_rounds.add((self.rounds, hero))
            self.talk(f"棋盘:没有可用候选格，本回合跳过 {hero} 上阵")
            return None
        self.deploy_position_sequences[hero] = (self.rounds, candidates)
        round_number, index = self.deploy_position_attempts.get(
            hero, (self.rounds, 0)
        )
        if round_number != self.rounds:
            index = 0
        occupied_by_other = {
            board_hero.cell
            for name, board_hero in self.board.heroes.items()
            if name != hero
        }
        for candidate_index in range(index, len(candidates)):
            cell = candidates[candidate_index]
            if cell in occupied_by_other:
                continue
            self.deploy_position_attempts[hero] = (
                self.rounds,
                candidate_index,
            )
            return cell
        self.deploy_position_skipped_rounds.add((self.rounds, hero))
        self.talk(f"棋盘: {hero} 的三个候选位置都被其他英雄占用，本回合跳过")
        return None

    def _advance_deploy_position(self, hero: str, failed_cell: tuple[int, int]) -> None:
        round_number, candidates = self.deploy_position_sequences.get(
            hero, (self.rounds, deploy_position_candidates(hero))
        )
        if round_number != self.rounds:
            candidates = deploy_position_candidates(hero)
        round_number, index = self.deploy_position_attempts.get(
            hero, (self.rounds, 0)
        )
        if round_number != self.rounds:
            index = 0
        next_index = index + 1
        if next_index < len(candidates):
            self.deploy_position_attempts[hero] = (self.rounds, next_index)
            row, column = candidates[next_index]
            self.talk(
                f"上阵位置失败:{hero} 第{failed_cell[0]}排第{failed_cell[1]}列未生效，"
                f"直接尝试候选位{next_index + 1}（第{row}排第{column}列）"
            )
            return
        self.deploy_position_attempts.pop(hero, None)
        self.deploy_position_sequences.pop(hero, None)
        self.deploy_position_skipped_rounds.add((self.rounds, hero))
        self.talk(f"上阵失败:{hero} 三个候选位置均未生效，本回合跳过该英雄")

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
        """执行当前候选位；失败后由 watcher 直接切换下一个候选位。"""
        return self.deploy_hero(
            frame,
            card,
            hero,
            fixed,
            detail=detail,
            bench_snapshot=bench_snapshot,
        )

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
        没增加就撤回本次记录,按该英雄的候选位置顺序直接重试。拖之前不再
        截帧做"第二帧复现"复核--那是 2026-11-29 实机"假猪八戒"教训的
        原方案,同步复核一只要多花约 1 秒;偶发的镜像/天赋牌误认由拖后
        核对 + 每回合最多 DEPLOY_TRIES_PER_ROUND 次封顶兜住。
        """
        population = None if lineups.ali_mode else frame_population(frame)
        if population and population[0] >= population[1] and hero not in self.board.heroes:
            return False  # 满位不拖新英雄，同名合成不受限制。
        # 同名英雄的待确认记录不能被新拖拽覆盖：否则计时会反复重置，
        # 既永远到不了失败回滚，也绕过失败冷却，形成每隔几秒就重复拖拽。
        # 多张同名牌仍可连续上阵，但必须等上一张确认后再拖下一张。
        if any(pending_hero == hero for pending_hero, _cell in self.watch_deploy):
            return False
        if self._deploy_position_skipped(hero):
            return False
        candidate = self._next_deploy_cell(hero, fixed)
        if candidate is None:
            self.talk(f"棋盘: {hero} 的三个候选位置当前都不可用，跳过上阵")
            return False
        cell, point = self.deploy_point(hero, candidate)
        if point is None or cell is None:
            self.talk(f"棋盘:没有空闲格了,先不上阵 {hero}")
            self._block(f"上阵{hero}", 8.0)
            return False
        if self._blocked(f"上阵{hero}"):
            return False
        if self._deploy_capped(hero):
            return False
        if lineups.ali_mode and self.execute:
            source = action_regions.card_bounds(card)
            hit = action_regions.board_cell(self.config,point)
            intended = action_regions.board_cell(self.config,wa.cell_center(self.config,*cell))
            if source is None or hit is None or hit != intended:
                return False
            if cell in self.board.occupied():
                self._advance_deploy_position(hero,cell)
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

        before = None if lineups.ali_mode else len(self._field_bar_points(frame.view))
        before_deployed = (None if lineups.ali_mode else
                           population[0] if population else read_deployed_count(frame.view))
        previous_hero = self.board.heroes.get(hero)
        previous_record = None
        if previous_hero is not None:
            previous_record = (
                previous_hero.row,
                previous_hero.column,
                previous_hero.level,
                previous_hero.quality,
                previous_hero.faction,
                list(previous_hero.equipment),
                previous_hero.awaken,
                previous_hero.deploy_count,
                list(previous_hero.screen_point)
                if previous_hero.screen_point is not None
                else None,
                previous_hero.seen,
            )
        # 2026-12-02 记录上场前备战席完整快照(数量/顺序/排名),用于校验上场是否成功。
        # 调用方通常已经读过 bench_cards,直接把快照传进来;只有没传时
        # 才在拖拽前补读一次,避免拖完再 OCR 一遍拖慢下一次动作。
        if bench_snapshot is None:
            try:
                bench_cards_before = bench_cards(frame, self.config)
                bench_snapshot = tuple(_name(c) for c in bench_cards_before)
            except Exception:
                bench_snapshot = None
        sent = self.use_bench_card(frame, card, hero, point, verify_destination=False)
        if self.execute and sent is False:
            return False
        self._note_deploy_try(hero)
        if lineups.ali_mode:
            stamp = getattr(frame,"capture_stamp",None)
            copies = sum(ali.name(n)==ali.name(hero) or
                         str(n).replace("·","")==str(hero).replace("·","")
                         for n in (bench_snapshot or ()))
            self._ali_deploy_source[(hero,cell)] = (stamp,max(1,copies))
        self.watch_deploy[(hero, cell)] = (
            before,
            time.time(),
            previous_record,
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
        if lineups.ali_mode:
            self.board.observed_population = None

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
            summary = self.board.as_dict(self.rounds)
            for line in wa.format_board_state(summary):
                self.talk(line)

    def _reconcile_empty_board(self, frame: Frame) -> None:
        """场上人数明确为 0 且部署确认等待已结束时，清除乐观上阵记录。"""
        # 待确认动作由下方 watcher 单独核验；让它先推进候选位置，避免在
        # 这里重复读人数并提前清掉重试状态。
        if self.watch_deploy or not self.board.heroes:
            return
        if lineups.ali_mode or read_deployed_count(frame.view) != 0:
            return
        stale_names = list(self.board.heroes)
        self.board.heroes.clear()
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
        if rule.get("目标类型") == "board_cell":
            # 烽火令指定召唤位置，不得误拖到英雄身上。
            rows, columns = self.battlefield_shape()
            free = self.board.free_cells(rows, columns, self.reserved_cells())
            if not free:
                return None, None
            row, col = free[0]
            return f"空格({row},{col})", wa.cell_center(self.config, row, col)
        if rule.get("名称") == "简易协作":
            # The chosen +3 goes only to the carry, not the generic first unit.
            # The game still chooses the separate +2 recipient at random.
            hero = ali.CARRY
            cell = self.board.cell_of(hero)
            if (cell is None or any(name == hero for name, _ in self.watch_deploy)
                    or any(name != hero and unit.cell == cell
                           for name, unit in self.board.heroes.items())):
                return None, None
            return hero, wa.cell_center(self.config, *cell)
        spec = rule.get("目标") or {}
        required_tag = effect_required_tag(rule)
        if spec.get("敌方"):
            # 心之引力要选敌方英雄;棋盘状态只记己方,宁可留着也不拖错人。
            if "敌方目标" not in self.hinted:
                self.hinted.add("敌方目标")
                self.talk("锦囊要指定敌方英雄,棋盘状态没有敌方信息,这类牌先留着")
            return None, None
        if lineups.ali_mode:
            # The board record is the authoritative position for Ali effects.
            # Keep the exact effect constraints, but do not re-detect blood bars.
            hit = self.board.target_cell(spec, hero_priority_order(), required_tag=required_tag)
            if hit is None:
                return None, None
            name, cell = hit
            if (any(n == name for n, _ in self.watch_deploy)
                    or any(n != name and h.cell == cell for n, h in self.board.heroes.items())):
                return None, None
            return name, wa.cell_center(self.config, *cell)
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
        if not any(key in spec for key in ("阵营", "品阶", "最低等级", "已觉醒", "场上")):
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
        *,
        verify_destination: bool = True,
    ) -> bool:
        """把备战席上识别到的那张牌拖到战场。

        起点直接用名称行 OCR 给出的横向中心(备战席卡牌检测会把最左边的
        效果牌当成别的角色,序号对不上)。``point`` 是固定席位(上阵英雄用),
        不给就落在战场默认落点。
        """
        return act.deploy_bench_card(
            frame,
            card,
            point,
            self.config,
            execute=self.execute,
            owner=self.owner,
            name=name,
            verify_destination=verify_destination,
        )

    def use_effect_card(
        self,
        frame: Frame,
        name: str,
        target: tuple[float, float] | None = None,
        picks: int = 1,
        source_card: dict | None = None,
    ) -> None:
        """拖到战场(或指定英雄身上)并处理随后弹出的选择界面。

        锦囊/无穷镜像/万镜都走这里;``target`` 是"指定目标"锦囊的落点,
        ``picks`` 是选择框里要选几张(五选二这类必须选完才算用完)。
        """
        # 2026-12-02 用户要求:记录最近使用的效果牌,用于验证是否应该弹出选择框
        self._last_used_effect = name

        # Preserve the legacy synchronous behavior for CLI and true multi-pick
        # cards. 遗志 also needs the confirmed result before changing the board.
        split = self.execute and getattr(wa, "_ADB_YIELD_ACTIONS", False) and picks == 1 and "遗志" not in name
        result = act.use_card_with_selection(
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
            **({"defer_single_pick":True} if split else {}),
            **({"source_view":frame.view,"source_card":source_card} if source_card is not None else {}),
        )
        if split and isinstance(result, dict) and result.get("deferred"):
            rule = effect_rule(name) or {}
            choose = bool(rule.get("选择") or rule.get("性质") == "二次选择")
            self._effect_followup = (name, time.monotonic() + (2.40 if choose else 1.10))

    def _try_yao_deer(self,frame,cards) -> bool:
        if frame.state!=STATE_PREP or self._effect_use_capped(YAO_DEER_HAND) or self._blocked(YAO_DEER_HAND):
            return False
        for card in cards:
            meta=card.get("special_card") or {}
            box=action_regions.card_bounds(card)
            if (str(card.get("text") or "").strip()!=YAO_DEER_HAND or
                    meta.get("key")!="player-yaomei:live:deer" or
                    card.get("identify_method")!="专项精确OCR" or
                    card.get("target_stale") or box is None):
                continue
            try:
                self.use_bench_card(frame,card,YAO_DEER_HAND,verify_destination=False)
            except frame_guard.TargetChanged as exc:
                self.talk(f"神奇小鹿未发出：{exc}")
                return bool(getattr(frame.view,"_wxq_consumed_frame",False))
            except frame_guard.ActionCancelled as exc:
                self._note_effect_use_try(YAO_DEER_HAND)
                self._block(YAO_DEER_HAND,4.)
                self.talk(f"神奇小鹿未发出：{exc}")
                return bool(getattr(frame.view,"_wxq_consumed_frame",False))
            self._note_effect_use_try(YAO_DEER_HAND)
            self._last_used_effect=YAO_DEER_HAND
            self._effect_followup=(YAO_DEER_HAND,time.monotonic()+8.)
            self.talk("策略：使用神奇小鹿，等待明确的秘技候选")
            return True
        return False

    def advance_effect_followup(self, frame: Frame) -> bool:
        """Resume one deferred effect on a normal, fresh main-loop frame."""
        pending = getattr(self, "_effect_followup", None)
        if pending is None:
            return False
        name, deadline = pending
        if getattr(frame, "screen", None) or frame.state in {
            STATE_LOBBY, STATE_PREGAME, STATE_AUCTION, STATE_TALENT,
            scene_bridge.AUCTION_WAIT, scene_bridge.AUCTION_CURTAIN,
        }:
            self._effect_followup = None
            return False
        if time.monotonic() > deadline:
            # The normal selection handler is still available for slow popups.
            self._effect_followup = None
            return False
        # This is the same explicit-title gate used by the old synchronous
        # selection path. The visible price/art by itself is not authorization.
        if not wa.effect_dialog_title_visible(frame.view):
            if lineups.ali_mode and getattr(frame,"_ali_direct_board",False) and frame.state==STATE_PREP:
                self._effect_followup=None
                self.talk(f"阿离：{name}本帧没有选择框，其他备战动作继续")
                return False
            return True
        options = wa.read_selection_options(frame.view, wa.selection_band(self.config), self.catalogs)
        if name==YAO_DEER_HAND:
            deer=[c for c in options if special_card_exact(c.get("text"),"yao_deer_choice")
                  and action_regions.card_bounds(c) is not None]
            if len(deer)<2 or len(deer)!=len(options):
                return True
            chosen=deer[0]
            clicked=act.select_effect_option(frame,chosen,self.config,execute=self.execute,
                owner=self.owner,detail=f"神奇小鹿：{chosen['text']}")
            if clicked is not False:
                self._effect_followup=None
                self._block("锦囊选择框",HERO_CHOICE_BLOCK_SECONDS)
            return True
        if len(options) < 2 or not any(option.get("match") for option in options):
            return True
        option, reason = wa.choose_selection(
            options, wa.hero_priority(self.config), wa.effect_priority(self.config),
            None, wa.equipment_strategy(), [hero.name for hero in self.board.heroes.values()],
            self._hero_equip_types(),
        )
        clicked = act.select_effect_option(
            frame, option, self.config, execute=self.execute, owner=self.owner,
            detail=f"{name}：{choice_label(option)}（{reason}）",
        )
        if clicked is False:
            return True
        self._effect_followup = None
        self._block("锦囊选择框", HERO_CHOICE_BLOCK_SECONDS)
        return True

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
            source_view=frame.view,source_bbox=action_regions.card_bounds(card) if card else None,
        )

    def _equip_point_for_hero(
        self,
        frame: Frame,
        hero: str,
        cell_point: tuple[float, float],
    ) -> tuple[float, float] | None:
        """装备要拖到英雄身体的哪个点:格子内最近血条,找不到时不能把同一装备拖给别的英雄。"""
        cell = self.board.cell_of(hero)
        if cell is None:
            return None
        if lineups.ali_mode:
            return self._ali_bounded_hero_drop(frame,hero,cell_point)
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
        return self._nearest_bar_point(bars, cell_point)

    def equip_points(
        self, frame: Frame, point: tuple[float, float] | None = None
    ) -> list[tuple[float, float]]:
        """把装备往哪儿拖:先试指定英雄的席位,再试场上英雄(血条),最后默认落点。"""
        if lineups.ali_mode:
            return [point] if point is not None else [wa.cell_center(self.config,*h.cell) for h in self.board.heroes.values()]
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
            normalize(str(item.get("name") or "")): item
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
                item = basic.get(normalize(name))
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
            target_bbox=action_regions.board_cell(self.config,point),
        )
        # 2026-12-02 用户要求:记录点击装备动作
        if self.execute:
            wa.record_command(
                f"点击装备 {hero.name} ({point[0]:.0f},{point[1]:.0f}) 打开成装选择({item['name']})"
            )
        if not self.execute:
            return True
        strategy = wa.equipment_strategy()
        choice_frame=SimpleNamespace(view=wa.fresh_game_view(),rect=frame.rect)
        options = wa.equipment_fan_options(
            choice_frame.view,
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
            choice_frame,
            chosen["point"],
            f"合成成装 {chosen['name']}",
            target_bbox=action_regions.card_bounds(chosen),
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
            chosen["name"] if normalize(name) == normalize(item["name"]) else name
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

    def _ali_carry_equipment_slot(self):
        carry=self.board.heroes.get(ali.CARRY) if lineups.ali_mode else None
        return carry if carry is not None and len(carry.equipment)<MAX_EQUIP_SLOTS else None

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
        if lineups.ali_mode:
            carry = self._ali_carry_equipment_slot()
            if carry is None or any(key[0]==carry.name for key in self.watch_deploy):
                return None,None
            return carry.name,wa.cell_center(self.config,*carry.cell)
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
            normalize(str(item.get("name", ""))): item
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
                item = index.get(normalize(name))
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
            item = index.get(normalize(icon["name"]))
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
        """有指定英雄时只用其在场落点；最多执行一次动作。"""
        failed = getattr(self, "_equipment_failed_round", {})
        if failed.get(name, -1) == self.rounds:
            return False
        if lineups.ali_mode:
            carry = self._ali_carry_equipment_slot()
            if (carry is None or hero != carry.name or any(key[0]==hero for key in self.watch_deploy)
                    or action_regions.card_bounds(card or {}) is None):
                return False
            # The body detector tolerates feet outside the seat, but the drag needs
            # an actual calibrated destination. Use the recorded seat center.
            target = wa.cell_center(self.config,*carry.cell)
            if action_regions.board_cell(self.config,target) != frame_guard.from_xywh(
                    wa.cell_rect(self.config,*carry.cell)):
                return False
            targets = [target]
        elif hero is not None:
            if point is None or any(key[0] == hero for key in self.watch_deploy):
                return False
            verified = self._equip_point_for_hero(frame, hero, point)
            if verified is None:
                return False
            targets = [verified]
        else:
            targets = self.equip_points(frame, point)[:1]
        for target in targets:
            self.talk(
                f"策略3:把 {name} 拖到英雄位置"
                f"({target[0]:.2f}, {target[1]:.2f})"
                + (f",目标 {hero}" if hero else "")
            )
            direct = bool((card or {}).get("direct_equip")) and card is not None
            if direct:
                # 成装/特殊装备（套娃枪等）没有锻造四选一，直接拖到英雄身上。
                if self.use_bench_card(frame, card, name, target) is False:
                    return False
                result = {"recipe": name, "hero": hero, "card": name}
            else:
                try:
                    result = self.equip(frame, name, target, hero, card)
                except (RuntimeError, ValueError) as exc:
                    self.talk(f"跳过这个位置:{exc}")
                    continue
            after_frame = Frame(True, read_state=False)
            after = bench_cards(after_frame, self.config)
            if not getattr(after_frame, "_board_bench_readable", True):
                self.talk(f"策略3:{name} 操作后备战席未确认，不能判定已装上")
                return False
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
            self.talk(f"策略3:{name} 还在备战席，本回合先不重复拖拽。")
        failed[name] = self.rounds
        self._equipment_failed_round = failed
        self._block(name)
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
            frame=frame,target_bbox=action_regions.card_bounds(card),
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

    def _sold_from_field(self, bars, in_cell, previous) -> bool:
        """仅在拖拽发出后检查一次结果，不用血条选择出售起点。"""
        before = bars(previous)
        after = bars(Frame(True, read_state=False).view)
        return not any(in_cell(point) for point in after) and (
            any(in_cell(point) for point in before) or len(after) < len(before)
        )

    def sell_bench_card(self, frame: Frame, card: dict[str, Any], name: str) -> None:
        """仅出售目录精确识别的英雄卡：从备战席卡位垂直向下拖到底部。"""
        hero = _hero_name(card)
        if (
            _category(card) != "英雄"
            or not card.get("catalog_exact")
            or not hero
            or hero != name
            or not self._is_catalog_hero(hero)
        ):
            message = f"安全拦截:仅允许出售精确识别的英雄卡({name})"
            self.talk(message)
            raise RuntimeError(message)
        # 2026-12-01 用户确认:出售英雄时商店也会自动折叠,不需要手动收起。
        centre = float(card["centre"]) / frame.view.width
        start = (centre, wa.hand_click_y(self.config))
        if not self.execute:
            self.talk(f"演练:把英雄卡 {name} 垂直向下拖到出售区。")
            return
        target = (centre, wa.SELL_DROP_Y)
        act.drag(
            frame.rect,
            start,
            target,
            f"出售英雄卡 {name}",
            execute=True,
            owner=self.owner,
            detail="垂直向下拖到出售区",
            frame=frame,target_boxes=(action_regions.card_bounds(card),),board_exit=True,
        )
        if self._sold_from_bench(name, card):
            self.talk(f"已出售英雄卡 {name}(向下拖拽)")
            wa.record_action_result(f"出售 {name}", True, "向下拖到出售区")
            return
        wa.record_action_result(f"出售 {name}", False, "向下拖拽后仍在备战席")
        raise RuntimeError(f"{name} 向下拖拽后仍在备战席(可能禁止售卖)")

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
        """场上出售从棋盘记录格中心拖出，不重新识别英雄或人数。"""
        if not self._is_catalog_hero(hero):
            message = f"安全拦截:场上出售仅允许英雄目录中的英雄({hero})"
            self.talk(message)
            raise RuntimeError(message)
        if getattr(frame.view, "_wxq_consumed_frame", False):
            raise frame_guard.ActionCancelled("场上出售需要新的有效画面")
        if not self.execute:
            self.talk(f"演练:把场上的英雄 {hero} 垂直向下拖到出售区。")
            return
        recorded_cell = self.board.cell_of(hero)
        if recorded_cell is None:
            raise frame_guard.ActionCancelled(f"{hero} 没有上阵位置记录")
        cell = recorded_cell
        point = wa.cell_center(self.config, *cell)
        source = frame_guard.from_xywh(wa.cell_rect(self.config, *cell))
        act.drag(
            frame.rect,
            point,
            (point[0], wa.SELL_DROP_Y),
            f"出售场上英雄 {hero}",
            execute=True,
            owner=self.owner,
            detail=f"按棋盘记录第{cell[0]}排第{cell[1]}列拖到出售区",
            frame=frame,target_boxes=(source,),board_exit=True,
        )

        left, right, top, bottom = self._field_bar_bounds()

        def bars(view: Image.Image) -> list[tuple[float, float]]:
            return board_heroes(
                view,
                top_fraction=top,
                bottom_fraction=bottom,
                bar_offset=0.10,
                left_fraction=left,
                right_fraction=right,
            )

        if self._sold_from_field(bars, lambda point: self._bar_in_cell(point, cell), frame.view):
            self.talk(f"已出售场上英雄 {hero}(向下拖拽)")
            wa.record_action_result(f"出售场上英雄 {hero}", True, "向下拖到出售区")

            # 2026-12-02 用户要求:下场时更新棋盘状态信息
            if hero in self.board.heroes:
                deploy_count = self.board.heroes[hero].deploy_count
                self.talk(f"棋盘:{hero} 已下场(上场次数:{deploy_count})")
            return
        raise RuntimeError(f"{hero} 向下拖拽后仍在场上(可能禁止售卖)")

    def _attempt_field_sale(self, frame, hero, cell, *, trigger=False):
        """True means end this frame, even if the action was rejected."""
        key = f"卖场上{hero}"
        if self._blocked(key):
            return False
        if getattr(frame.view, "_wxq_consumed_frame", False):
            return True
        try:
            self.sell_field_hero(frame, hero, cell)
        except StaleFieldRecord as exc:
            if trigger:
                self._finish_pending_sale(hero)
            self.board.remove(hero)
            self.board.save(BOARD_STATE_PATH, self.rounds)
            self.talk(f"棋盘记录过期:{exc}，已从棋盘状态移除")
        except frame_guard.ActionCancelled as exc:
            # No drag was sent. Do not recapture/sell another card or reuse this frame.
            self._block(key, 15.0)
            self.talk(f"跳过出售:{exc}")
        except RuntimeError as exc:
            if trigger:
                if self._rescue_pending_sale(hero):
                    self._finish_pending_sale(hero)
                    return True
                tries = self.pending_sale_tries.get(hero, 0) + 1
                self.pending_sale_tries[hero] = tries
                if tries >= PENDING_SALE_TRIES:
                    self._give_up_pending_sale(hero, str(exc))
                else:
                    self._block(key, 2.0)
                    self.talk(f"这次没卖成({exc}),下一帧再试")
            else:
                self._block(key, 15.0)
                self.talk(f"跳过出售:{exc}")
        else:
            self.board.remove(hero)
            self.board.save(BOARD_STATE_PATH, self.rounds)
            self._block(key, 6.0)
            self.talk(f"棋盘:{hero} 已出售")
            if trigger:
                self._finish_pending_sale(hero)
        return True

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

    def _limit_purchase_energy(self, raw: int | None) -> int | None:
        """Use observed energy or a lower reserved balance, never deduct twice."""
        ceiling = getattr(self, "_fast_energy_ceiling", None)
        if ceiling and (ceiling[0] != self.rounds or raw is not None and raw <= ceiling[1]):
            self._fast_energy_ceiling = ceiling = None
        if raw is None:
            return None
        effective = min(raw, ceiling[1]) if ceiling else raw
        refresh = self._ali_refresh_balance
        if refresh is not None and self.refresh_pending and refresh[0]==self.rounds:
            effective = min(effective,refresh[1])
        for item in self.pending_buys:
            if item.get("fast") and item.get("round") == self.rounds:
                before, price = item.get("energy"), item.get("price")
                if before is not None and price is not None:
                    effective = min(effective, max(0, int(before) - int(price)))
        return effective

    def _reserve_confirmed_buy(self, pending, raw):
        self._note_ali_purchase(pending)
        before, price = pending.get("energy"), pending.get("price")
        if (pending.get("round") != self.rounds or before is None or price is None):
            return
        balance = max(0, int(before) - int(price))
        if raw is None or raw > balance:
            self._fast_energy_ceiling = (self.rounds, balance)

    def _note_ali_purchase(self, pending):
        if not lineups.ali_mode:
            return
        pending["_ali_confirmed"] = True
        hero = ali.name(pending.get("name"))
        if hero == ali.OPENER:
            self._ali_opener_bought = True
        stamp = pending.get("started_at")
        if stamp is not None:
            purchases = self._ali_stage_purchases(4).get(hero)
            if purchases is not None and stamp not in purchases:
                purchases.add(stamp)
                self.talk(f"阿离：本局已确认购买{hero} {len(purchases)}/{ali.SHOP_GOAL_COPIES} 张")
        if hero != ali.COINER:
            return
        stamp = pending.get("started_at")
        if stamp is None or stamp in self._ali_counted_purchases:
            return
        self._ali_counted_purchases.add(stamp)
        self.talk(f"阿离：本局已购买李元芳 {len(self._ali_counted_purchases)}/4 张")

    def buy(
        self,
        frame: Frame,
        slot: int,
        name: str | None = None,
        price: int | None = None,
        energy: int | None = None,
        *,
        fast: bool = False,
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
        if self.execute and name and not s2_catalog.current_shop_identity(name):
            self.talk(f"购买 {label} 取消:不在 S2 正式普通牌目录")
            return False
        if lineups.ali_mode and not self._ali_shop_allowed(label,getattr(frame,"_buy_bench_cards",())):
            return False
        point = None if self.execute else self.shop_slot_points.get(int(slot))
        pair_token = getattr(frame,"_ali_buy_pair_token",None)
        if self._blocked(f"购买{label}") or any(
            pending.get("slot") == int(slot) or (pending.get("fast") and
            not getattr(frame,"_ali_direct_shop",False)
            and (pair_token is None or pending.get("pair_token") is not pair_token))
            for pending in self.pending_buys
        ):
            return False

        if self.execute and (fast or getattr(self, "_fast_energy_ceiling", None)
                             or any(p.get("fast") for p in self.pending_buys)):
            raw = frame_energy(frame, self.config)
            budget = self._limit_purchase_energy(raw)
            if budget is None or price is None or budget < price:
                return False
            energy = min(energy, budget) if energy is not None else budget
            # A legacy branch can still buy while a confirmed debit is in
            # flight. Carry the reservation discipline across that boundary.
            fast = fast or getattr(self, "_fast_energy_ceiling", None) is not None

        # 2026-12-04 提速：用这一帧现成的店牌读数核对，不再额外截一帧
        # （每次买牌省约 0.5~1 秒）。拍下这一帧后商店若真的换了，下一帧
        # 的 pending_buys 核对会发现，不会重复买。
        target_bbox = None
        shop_signature = None
        if self.execute:
            try:
                verify_heroes = frame_shop_cards(frame, self.shop_slots())
                item = next((h for h in verify_heroes
                             if int(h.get("slot") or 0)==int(slot)
                             and str(h.get("name") or h.get("match_name") or "")==label),None)
                if item is None:
                    self.talk(f"购买 {label} 取消:原牌位已变")
                    return False
                target_bbox = action_regions.card_bounds(item)
                if target_bbox is None:
                    self.talk(f"购买 {label} 取消:未返回完整牌位范围")
                    return False
                point = action_regions.target_center(target_bbox)
                if (getattr(frame, "round", None) == self.rounds
                        and frame.state == STATE_PREP and not self.refresh_pending):
                    shop_signature = art.row_signature(frame.view, self.shop_slots())
            except Exception as exc:
                self.talk(f"购买 {label} 二次验证失败:{exc},取消购买")
                return False

        if point is None:
            return False
        if not self.click(
            frame,
            point,
            f"购买 {label}",
            verify=False,
            target_bbox=target_bbox,
        ):
            self.talk(f"购买 {label} 未发出；见上方取消原因")
            return False
        if not self.execute:
            return True
        if lineups.ali_mode:
            self._ali_claim_shop_purchase(label)
        now = time.time()
        self.pending_buys.append(
            {
                "name": label,
                "slot": int(slot),
                "price": price,
                "energy": energy,
                "attempts": 1,
                "clicked_at": now,
                "started_at": now,
                "round": self.rounds,
                "fast": fast,
                "pair_token": pair_token,
                "shop_signature": shop_signature,
                "bench_before": (
                    (self._ali_hero_copies(frame._buy_bench_cards,label) if pair_token is not None
                     else self._exact_bench_count(frame._buy_bench_cards,label)) + sum(
                        1 for order in self.pending_buys if pair_token is not None
                        and order.get("pair_token") is pair_token
                        and ali.name(order["name"]) == ali.name(label))
                    if hasattr(frame,"_buy_bench_cards") else None
                ),
            }
        )
        # 交叉验证:记录购买时的能量余量,settle 时用实际扣费核对
        self.talk(
            f"购买记录:{label} 售价 {price} 能量,"
            f"购买前余量 {energy},扣费后期望 {energy - price if (price is not None and energy is not None) else '?'}"
        )
        return True

    @staticmethod
    def _exact_bench_count(cards, name):
        return sum(1 for card in cards if _hero_name(card) == name
                   and _name(card) == name and card.get("catalog_exact")
                   and not card.get("target_stale") and not card.get("special_card")
                   and action_regions.card_bounds(card) is not None)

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
            before = pending.get("bench_before")
            exact_count = (self._ali_hero_copies if pending.get("pair_token") is not None
                           else self._exact_bench_count)
            if before is not None and exact_count(cards,name) > before:
                # A new exact actionable card already materialized: no fixed
                # wait, no reread of energy, no extra frame or repeat click.
                self.pending_buys.remove(pending)
                self._note_ali_purchase(pending)
                if pending.get("fast"):
                    self._reserve_confirmed_buy(pending, frame_energy(frame, self.config) if frame else None)
                self._block(f"购买{name}", 3.0)
                self._recent_verified_buys[name]=(float(pending["started_at"]), time.monotonic()+8)
                self.talk(f"购买 {name} 已生效（新卡已在备战席，优先上阵）")
                wa.record_action_result(f"购买 {name}", True, "备战席精确同名数量增加")
                continue
            if now - float(pending["clicked_at"]) < 0.8:
                continue  # Only indirect evidence/retry still needs its original grace period.
            on_bench = before is None and any(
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
                frame_energy(frame, self.config) if frame is not None else None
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
            if pending.get("pair_token") is not None:
                # A single debit or global name disappearance cannot confirm
                # two purchases (especially two copies of the same hero).
                slot_row = next((r for r in (heroes or ()) if r.get("slot") == pending["slot"]),None)
                left_shop = bool(slot_row and (
                    slot_row.get("state") in {"sold","empty"} or
                    (slot_row.get("match_name") and ali.name(slot_row.get("match_name")) != ali.name(name)
                     and float(slot_row.get("score") or 0) >= .72)))
                on_bench = charged_ok = False
            if on_bench or left_shop or charged_ok:
                self.pending_buys.remove(pending)
                self._note_ali_purchase(pending)
                if pending.get("fast"):
                    self._reserve_confirmed_buy(pending, energy_after)
                self._block(f"购买{name}", 3.0)
                # This is not license to act on an unrecognized slot. Once the
                # exact card becomes visible, it can take priority for 8 s.
                if name in must_heroes() or name in extra_heroes():
                    self._recent_verified_buys[name]=(float(pending["started_at"]), time.monotonic()+8)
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
            capped = lineups.ali_mode and ali.name(name) in ali.SHOP_CAPS
            if (shop_names is None or pending.get("fast") or lineups.ali_mode) and not timed_out:
                continue  # capped orders are not blindly sent again
            if (
                int(pending["attempts"]) < 2
                and not pending.get("fast")
                and not capped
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
                    box = action_regions.card_bounds(hit)
                    if box is None:
                        continue
                    point = action_regions.target_center(box)
                    self.talk(f"购买 {name} 没生效,补点一次(第二击)")
                    if not self.click(
                        frame,
                        point,
                        f"购买 {hit.get('name') or name}",
                        verify=False,target_bbox=box,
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
                if getattr(frame,"state",None) != STATE_BATTLE:
                    self.hold_shop(frame, name, int(price), int(energy))
                    return True
            self._block(f"购买{name}", 30.0)
            self.talk(f"购买 {name} 连试 2 次都没生效,本回合先放弃")
        return acted

    # -- 商店经济 ---------------------------------------------------------
    def shop_price(self, frame: Frame, hero: dict[str, Any]) -> int | None:
        """这张牌的能量售价。

        2026-11-30 修复:之前把 hero_info 的**品阶**当费用返回,导致 1~2 阶
        英雄误判便宜(买不起)、4~5 阶英雄误判贵(攒钱错过时机)。

        - **英雄**:购买费用固定 3 能量(用户确认),不看品阶。
        - **效果牌**:读 S2 正式服 2.0.1.2 基础目录的 ``shopCost`` 字段；
          没写费用/目录为 0 时优先读当前牌面的标价，避免误作免费。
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
                    if isinstance(cost, dict):
                        cost = cost.get("count") if cost.get("type") == 1 else None
                    if isinstance(cost, int) and cost > 0:
                        return cost
                    # 0 may denote a generated card or a transient discount;
                    # do not infer a free shop purchase without visual evidence.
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
        return frame_shop_price(frame, self.config, int(hero.get("slot") or 0))

    def energy_now(self, frame: Frame) -> int | None:
        """读一次剩余能量,顺手更新状态机(读不到就保留上一次读数)。"""
        energy = frame_energy(frame, self.config)
        if energy is not None:
            self.energy = energy
            self.board.energy = energy
        return self._limit_purchase_energy(energy)

    def hold_shop(
        self, frame: Frame, name: str, price: int, energy: int
    ) -> bool:
        """能量买不起:不点购买,锁定商店等下一回合。返回 True 表示这一帧点了锁定。

        锁定按钮是个开关--已经锁着再点会解锁,所以只在**确认未锁定**并且
        本回合还没点过时点一次;已经锁着的商店(不管是谁锁的)都不再点。
        """
        locked = frame_shop_lock(frame, self.config)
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
                "锁定商店",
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

    def unlock_shop(self, frame: Frame) -> bool:
        """解开我们自己锁的商店(要留的牌已经买到了、或者不在商店里了)。"""
        if not self.click(
            frame,
            wa.shop_lock_center(self.config),
            "解锁商店",
            verify=False,
        ):
            return False
        self.lock_round = None
        self.hold_target = None
        self.shop_locked = False
        self.board.shop_locked = False
        self.board.save(BOARD_STATE_PATH, self.rounds)
        return True

    def note_shop_state(self, frame: Frame) -> None:
        """读剩余能量、商店锁定、商店展开/折叠;有变化就写进棋盘状态并报一行。"""
        energy = frame_energy(frame, self.config)
        is_open = shop_open(frame)
        # 2026-11-30 用户要求:商店展开/折叠作为一个状态分量(备战/战斗都记)。
        shop_fold = "展开" if is_open is True else "折叠" if is_open is False else "未知"
        # 商店折叠时锁定按钮不显示,那边只是一块青色背景,读出来会像"已
        # 锁定";只在商店展开时读锁定状态。
        locked = (
            frame_shop_lock(frame, self.config)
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

    def _shop_toggle_inflight(self, frame: Frame, opened: bool) -> bool:
        pending = self._shop_toggle_pending
        if pending is None:
            return False
        want, source_stamp, started = pending
        if frame.captured_at <= source_stamp:
            return True
        if opened == want:
            # Opposite requests must not use the same frame that just confirmed
            # the toggle; let the action/decision pipeline see one more frame.
            if self._shop_toggle_confirmed_at != frame.captured_at:
                self._shop_toggle_confirmed_at = frame.captured_at
                return True
            return True
        if self._shop_toggle_confirmed_at is not None:
            # A single contradictory flicker is not evidence for another click.
            if time.monotonic() - started < 1.15:
                return True
            self._shop_toggle_pending = None
            return False
        if time.monotonic() - started < 1.15:
            return True
        self._shop_toggle_pending = None
        return False

    def _ali_wait_shop_open(self, frame, opened):
        """One successful toggle per folded episode; the next fresh open frame releases it."""
        pending = self._shop_toggle_pending
        if pending is None or pending[0] is not True:
            return False
        if frame.captured_at <= pending[1] or opened is not True:
            return True  # No timer-based re-click on an unconfirmed opening.
        self._shop_toggle_pending = self._shop_toggle_confirmed_at = None
        self.expand_wait_until = 0.0
        self.expand_tries = 0
        return False

    def _note_shop_toggle(self, frame: Frame, want: bool) -> None:
        self._shop_toggle_pending = (want, frame.captured_at, time.monotonic())
        self._shop_toggle_confirmed_at = None

    def _release_shop_toggle(self, frame: Frame, opened: bool) -> None:
        pending = self._shop_toggle_pending
        if (pending is not None and opened == pending[0]
                and self._shop_toggle_confirmed_at is not None
                and frame.captured_at > self._shop_toggle_confirmed_at):
            self._shop_toggle_pending = None

    def expand_shop(self, frame: Frame) -> bool:
        """备战里商店折叠了就点右下角能量按钮展开。

        返回 True 表示这一帧只在等商店打开(或者刚点了展开),不要再做别的
        动作--尤其是别在同一两帧里去点"准备/开战",那会在商店打开前开战。
        2026-12-01 改善频繁开关:批量操作模式下不急着展开,等批量做完。
        """
        # 准备收店后的动画可能被误读成折叠。不要让购牌流程反向点开。
        if self._shop_ready_round == self.rounds:
            return False
        opened = shop_open(frame)
        if opened is None:
            return False  # no identified toggle; other recognized fields remain usable
        if lineups.ali_mode:
            if self._ali_wait_shop_open(frame, opened):
                return True
        else:
            self._release_shop_toggle(frame, opened)
            if self._shop_toggle_inflight(frame, opened):
                return True
        if opened:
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
        self._note_shop_toggle(frame, True)
        self.expand_tries += 1
        self._block("展开商店", SHOP_EXPAND_BLOCK_SECONDS)
        self.expand_wait_until = time.time() + SHOP_EXPAND_WAIT_SECONDS
        return True

    def shop_state(self, frame: Frame) -> str:
        """商店展开/折叠作为一个状态分量返回('展开'/'折叠')。

        备战/战斗中都记录它:备战时商店展开会遮挡战场,战斗时通常折叠。
        """
        opened=shop_open(frame)
        return "展开" if opened is True else "折叠" if opened is False else "未知"

    def safe_selection_step(self, frame: Frame) -> bool:
        """Recover from a bad frame or canceled choice without leaving the match loop."""
        try:
            return self.selection_step(frame)
        except (RuntimeError, ValueError, KeyError, OSError) as exc:
            self.talk(f"锦囊选择暂未确认：{exc}，下一帧重识别")
            return True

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
        if options and "wide_slot" in options[0]:
            # 整组卡名是实测英雄，不用可能把三选一错标为效果牌的模板覆盖。
            selection_kind = "英雄"
        elif filtered:
            options = filtered
        # 2026-11-30 用户规则:判断为效果牌选择画面时,再检查右侧刷新按钮。
        # 没有刷新按钮才确认效果牌选择;有的话推翻判断,是商店,不点卡牌。
        if _shop_refresh_text_visible(frame.view):
            return False
        bounded = [option for option in options if action_regions.card_bounds(option) is not None]
        if not bounded:
            known_page = bool(selection_kind or frame.state == scene_bridge.SELECTION)
            readings = "、".join(f"{option.get('text', '?')}→{choice_label(option)}"
                                   for option in options)
            key = f"锦囊候选缺边界:{self.rounds}:{readings}"
            if key not in self.hinted:
                self.hinted.add(key)
                self.talk(f"锦囊候选未确认（缺单卡边界）：{readings}")
                if self.execute:
                    try:
                        wa.save_new_screen(frame.view, "锦囊候选缺边界")
                    except OSError as exc:
                        self.talk(f"锦囊诊断图保存失败：{exc}")
            # Unknown pages must not be promoted from OCR readings alone.
            return known_page
        if not selection_kind and not frame.state == scene_bridge.SELECTION:
            distinct_boxes = {action_regions.card_bounds(option) for option in bounded}
            if len(distinct_boxes) < 2 and not wa.effect_dialog_title_visible(frame.view):
                return False
        listing = "、".join(choice_label(option) for option in bounded)
        choice, reason = wa.choose_selection(
            bounded,
            wa.hero_priority(self.config),
            wa.effect_priority(self.config),
            None,
            wa.equipment_strategy(),
            [hero.name for hero in self.board.heroes.values()],
        )
        label = choice_label(choice)

        kind_text = f"{selection_kind}选择" if selection_kind else "类型未知"
        self.talk(f"锦囊选择框({kind_text}):候选 {listing} → {label}({reason})")
        wa.set_action_context(f"第{max(1, self.rounds)}回合 锦囊选择")
        try:
            clicked = act.select_effect_option(
                frame, choice, self.config, execute=self.execute, owner=self.owner,
                detail=f"{label}({reason})",
            )
        except frame_guard.ActionCancelled as exc:
            self.talk(f"锦囊选择取消：{exc}，下一帧重识别")
            return True
        if clicked is False:
            return True
        self._block("锦囊选择框", HERO_CHOICE_BLOCK_SECONDS)
        return True

    def _fill_open_seat(self, frame: Frame, cards: list[dict[str, Any]], *, bench_snapshot=None) -> bool:
        """有空位就优先上现成的阵容英雄，不等到残血才补。"""
        if getattr(self, "_waiting_battle", False) or not (
            getattr(frame, "visual_vote", {}).get("board_context", {}).get("confirmed")
            or getattr(frame, "visual_vote", {}).get("prep_controls_verified")
            or (lineups.ali_mode and scene_bridge.ali_prep_action_phase(frame))
        ):
            return False
        must, extras = set(must_heroes()), extra_heroes()
        now=time.monotonic()
        self._recent_verified_buys={name:item for name,item in self._recent_verified_buys.items()
                                    if item[1] > now}
        candidates = [(card, hero) for card, hero in bench_hero_order(cards)
                      if (hero in must or hero in extras) and hero not in self.board.heroes
                      and not card.get("target_stale")
                      and (not self.execute or action_regions.card_bounds(card) is not None)]
        candidates.sort(key=lambda pair: not (
            pair[1] in self._recent_verified_buys and self._exact_bench_count((pair[0],),pair[1])
        ))
        if not candidates and not self.watch_deploy:
            return False
        population = frame_population(frame)
        if population is None or population[0] >= population[1]:
            return False
        if self.watch_deploy:
            return True
        if cancel_ready_button(frame.view) is not None:
            return False
        fixed, legacy = fixed_cells(), deploy_cells()
        for card, hero in candidates:
            target = fixed.get(hero) or legacy.get(hero) or (extras.get(hero) or {}).get("cell")
            if self.deploy_smart(frame, card, hero, target,
                                 detail=f"抢先补人口 {population[0]}/{population[1]}",
                                 bench_snapshot=(bench_snapshot if bench_snapshot is not None
                                                 else tuple(_name(c) for c in cards))):
                self._priority_pending = hero
                self.dropped.append(hero)
                purchased=self._recent_verified_buys.pop(hero,None)
                if purchased:
                    log_timing(f"耗时[购买到发出上阵 {hero}]:{time.time()-purchased[0]:.3f}秒")
                return True
            if getattr(frame.view,"_wxq_consumed_frame",False):
                return True
        return False

    def _settle_ali_deploy(self,frame,cards=None):
        if not self.watch_deploy or frame.state != STATE_PREP:
            return
        if cards is None and not getattr(frame,"_ali_worker_owned",False):
            cards = _bench_cards_from_pipeline(frame)
        current = getattr(frame,"capture_stamp",None)
        for key,(_bars,started,old,_bench,_old_pop) in list(self.watch_deploy.items()):
            hero,cell=key
            source_stamp,before=self._ali_deploy_source.get(key,(None,1))
            if (source_stamp is not None and (current is None or current <= source_stamp)
                    or getattr(frame.view,"_wxq_consumed_frame",False)):
                continue
            clear=getattr(frame,"_board_bench_readable",True) and cards is not None and all(
                not c.get("target_stale") and (_name(c) or c.get("geometry_kind")=="secret")
                for c in cards)
            current_cards = getattr(frame, "_board_bench_cards", cards)
            # A confirmed geometry count shrinking by one also proves the
            # source left even if other titles are obscured by the animation.
            # A recognition dropout without a geometry change is not proof.
            geometry_drop = (getattr(frame,"_board_bench_readable",True) and _bench is not None and current_cards is not None
                             and len(current_cards) == len(_bench)-1)
            confirmed=(clear or geometry_drop) and cards is not None and (
                self._ali_hero_copies(cards,hero)==before-1)
            # First newer frame settles the attempt, even when evidence is incomplete.
            del self.watch_deploy[key]
            self._ali_deploy_source.pop(key,None)
            if getattr(self,"_priority_pending",None)==hero:
                self._priority_pending = None
            if confirmed:
                if ali.name(hero)==ali.COINER and old is None:
                    self._ali_note_yuanfang_used(started,"上阵确认")
                frame_guard.note_deploy_outcome(hero,True)
                self.talk(f"棋盘确认上阵:{hero} 第{cell[0]}排第{cell[1]}列")
                wa.record_action_result(f"上阵 {hero}",True,"拖拽后新帧同名备战牌少一张")
            else:
                # Don't repeatedly drag when the game refused to place a unit.
                if old is None:
                    self.board.remove(hero)
                if cards is not None and self._ali_hero_copies(cards, hero) >= before:
                    self._advance_deploy_position(hero, cell)
                    self._block(f"上阵{hero}",.8)
                    self.talk(f"上阵未确认:{hero}；牌仍在备战席，暂跳过该动作，其他动作继续")
                else:
                    self.deploy_position_skipped_rounds.add((self.rounds,hero))
                    self.talk(f"上阵未确认:{hero}；备战席未读清，本回合不重复拖")
                wa.record_action_result(f"上阵 {hero}",False,"新帧未确认同名备战牌减少")
            self.board.save(BOARD_STATE_PATH,self.rounds)

    def _settle_deploy_watch(self, frame, population, *, fast=False):
        """Ali confirms the hand slot on a fresh frame; other modes retain their checks."""
        if lineups.ali_mode:
            self._settle_ali_deploy(frame)
            return
        if self.watch_deploy:
            now_ts = time.time()
            # Reuse this frame; do not read the bench to confirm a drag.
            deployed_now = population[0] if population else (
                None if fast else read_deployed_count(frame.view)
            )
            for (hero, cell), (
                before,
                started_at,
                previous_record,
                _bench_snapshot,
                deployed_before,
            ) in list(self.watch_deploy.items()):
                elapsed = now_ts - started_at
                if fast:
                    if not (getattr(frame, "captured_at", 0.0) > started_at
                            and deployed_before is not None and deployed_now == deployed_before + 1):
                        continue
                elif elapsed < 1.0:
                    continue
                if (
                    deployed_before is not None
                    and deployed_now is not None
                    and deployed_now > deployed_before
                ):
                    # 只有棋盘人数增加才确认成功；备战席变化本身不够。
                    del self.watch_deploy[(hero, cell)]
                    if getattr(self, "_priority_pending", None) == hero:
                        self._priority_pending = None
                    self.deploy_position_attempts.pop(hero, None)
                    self.deploy_position_sequences.pop(hero, None)
                    self.deploy_position_skipped_rounds.discard((self.rounds, hero))
                    if not self.watch_deploy:
                        self.board.save(BOARD_STATE_PATH, self.rounds)
                    if hero in self.board.heroes:
                        self.talk(
                            f"棋盘确认上阵:{self.board.heroes[hero].label()}"
                            f"(上场次数:{self.board.heroes[hero].deploy_count})"
                        )
                    frame_guard.note_deploy_outcome(hero,True)
                    wa.record_action_result(
                        f"上阵 {hero}", True, f"第{cell[0]}排第{cell[1]}列,场上人数增加"
                    )
                elif not fast and (elapsed > 5.0 or (
                    elapsed > 2.0 and getattr(self, "_priority_pending", None) == hero
                    and deployed_now is not None and deployed_before == deployed_now
                )):
                    # 5 秒内人数没有增加(包括备战席虽变化但实际未上场)→失败。
                    del self.watch_deploy[(hero, cell)]
                    if getattr(self, "_priority_pending", None) == hero:
                        self._priority_pending = None
                    if previous_record is None:
                        self.board.remove(hero)
                    else:
                        current = self.board.heroes.get(hero)
                        if current is not None:
                            (
                                current.row,
                                current.column,
                                current.level,
                                current.quality,
                                current.faction,
                                current.equipment,
                                current.awaken,
                                current.deploy_count,
                                current.screen_point,
                                current.seen,
                            ) = previous_record
                    if not self.watch_deploy:
                        self.board.save(BOARD_STATE_PATH, self.rounds)
                    frame_guard.note_deploy_outcome(hero,False)
                    wa.record_action_result(
                        f"上阵 {hero}", False, "拖拽后场上人数未增加,已撤销记录"
                    )
                    self.talk(
                        f"上阵核验失败:{hero} 第{cell[0]}排第{cell[1]}列未成功，"
                        "沿用本帧识别结果切换候选位置"
                    )
                    self._advance_deploy_position(hero, cell)

    def _fast_prep_allowed(self, frame):
        vote = getattr(frame, "visual_vote", {}) or {}
        return bool(self.execute and frame.state == STATE_PREP
                    and getattr(frame, "round", None) == self.rounds
                    and getattr(frame, "screen", None) is None
                    and not getattr(frame.view, "_wxq_consumed_frame", False)
                    and (vote.get("board_context", {}).get("confirmed")
                         or vote.get("prep_controls_verified"))
                    and not self._waiting_battle and not self.talent_selected_at
                    and not self.pending_sales and not getattr(self, "_effect_followup", None))

    def _fast_shop_buy(self, frame, must):
        """Confirm only the one changed shop slot; a full row change is a refresh."""
        started = time.perf_counter()
        if (len(self.pending_buys) != 1 or self.refresh_pending or self.watch_deploy
                or self.hold_target or self._shop_ready_round == self.rounds
                or getattr(self, "_shop_toggle_pending", None)
                or getattr(frame, "rule_shop_open", None) is not True):
            return False
        pending = self.pending_buys[0]
        old = pending.get("shop_signature")
        if (old is None or pending.get("round") != self.rounds
                or not 0 < getattr(frame, "captured_at", 0.0) - pending["clicked_at"] <= 2.0):
            return False
        slots = self.shop_slots()
        current = art.row_signature(frame.view, slots)
        index = int(pending["slot"]) - 1
        if current is None or current.shape != old.shape or not 0 <= index < len(current):
            return False
        distances = [art.signature_distance(a, b) for a, b in zip(old, current)]
        if distances[index] < 2 * REFRESH_SETTLE_DISTANCE or any(
            delta > REFRESH_SETTLE_DISTANCE for i, delta in enumerate(distances) if i != index
        ):
            return False
        cards = frame_shop_cards(frame, slots)
        vacated = next((c for c in cards if c["slot"] == index + 1), None)
        # An unrecognized card is not evidence of vacancy. Require the existing
        # back/blank detector AND disappearance confined to the purchased slot.
        if not vacated or vacated.get("kind") != "牌背":
            return False
        raw = frame_energy(frame, self.config)
        if raw is None or pending.get("price") is None or pending.get("energy") is None:
            return False
        self.pending_buys.pop(0)
        name = str(pending["name"])
        self._reserve_confirmed_buy(pending, raw)
        self._block(f"购买{name}", 3.0)
        if name in must or name in extra_heroes():
            self._recent_verified_buys[name] = (float(pending["started_at"]), time.monotonic() + 8)
        wa.record_action_result(f"购买 {name}", True, "原牌位已离店，其余牌位未变化")
        target = next((c for c in cards if c.get("name") in must), None)
        if not target or target.get("name") != target.get("match_name") or (
            target["name"] == name or float(target.get("score") or 0) < .72
            or action_regions.card_bounds(target) is None
        ):
            return False
        price, balance = self.shop_price(frame, target), self._limit_purchase_energy(raw)
        if price is None or balance is None or balance < price:
            return False
        log_timing(f"耗时[买牌快通道决策（不含点击）]:{time.perf_counter()-started:.3f}秒")
        return self.buy(frame, target["slot"], target["name"], price, balance, fast=True)

    def _fast_deploy(self, frame):
        """Fresh bench targets + population only; defer shop/energy/level OCR."""
        started = time.perf_counter()
        if (self.pending_buys or self.refresh_pending
                or getattr(self, "_shop_toggle_pending", None)
                or getattr(frame, "rule_shop_open", None) is None
                or self.board.updated_round != self.rounds
                or getattr(frame, "captured_at", 0.0) <= 0):
            return False
        population = frame_population(frame)
        if not population:
            return False
        if self.watch_deploy:
            if len(self.watch_deploy) != 1:
                return False
            self._settle_deploy_watch(frame, population, fast=True)
            if self.watch_deploy:
                return False
        if population[0] >= population[1] or population[0] != len(self.board.heroes):
            return False
        cards = bench_cards(frame, self.config)
        exact = [card for card in cards if (hero := _hero_name(card))
                 and self._exact_bench_count((card,), hero)]
        if not exact:
            return False
        log_timing(f"耗时[上阵快通道识别（不含拖拽）]:{time.perf_counter()-started:.3f}秒")
        return self._fill_open_seat(frame, exact, bench_snapshot=tuple(_name(c) for c in cards))

    def _ali_board(self):
        return [
            {"name": hero.name, "cell": list(hero.cell),
             "awakened": hero.awaken == 4 if hero.awaken else None,
             "equipment_count": len(hero.equipment)}
            for hero in self.board.heroes.values()
        ]

    def _ali_coin_notice(self, frame, observed, cards):
        """Live read-only reminder: a missing identity is not a missing hero."""
        coins = tuple(dict.fromkeys(ali.name(_name(card)) for card in cards
                                   if card.get("catalog_exact") and ali.name(_name(card)) in ali.COINS))
        if not observed.bench_readable:
            coins = ()
        if not coins and getattr(frame, "state", None) == STATE_PREP and isinstance(frame.view, Image.Image):
            now = time.monotonic()
            if now < getattr(self, "_ali_coin_title_next", 0.0):
                return
            self._ali_coin_title_next = now + 1.5
            coins = ali_observation.visible_coin_names(frame.view, wa.read_visible_texts)
        if not coins:
            self._ali_coin_notice_key = None
            return
        names = {ali.name(h.name) for h in self.board.heroes.values()}
        reasons = []
        if ali.ENGINE not in names:
            reasons.append("女帝未确认上场")
        proof = getattr(frame, "ali_coin_evidence", None)
        stamp = getattr(frame, "capture_stamp", None)
        current = stamp is not None and isinstance(proof, dict) and proof.get("capture_stamp") == stamp
        if not current or proof.get("umbrella") != "bound_carry":
            reasons.append("枫叶伞绑定未核实")
        if not current or ali.name(proof.get("yuanfang_target")) != ali.ENGINE:
            reasons.append("元芳联动女帝未核实")
        if not current or proof.get("carry_unique_max_equipment") is not True:
            reasons.append("公孙离装备数独占最高未核实")
        if all(c == "破损古币" for c in coins) and (
                not current or proof.get("broken_coin_verified") is not True):
            reasons.append("破损古币适用条件未核实")
        reason = "暂缓：" + "、".join(reasons) if reasons else "先手动给女帝一枚，核对公孙离是否涨级"
        key = (self.rounds, coins, reason)
        if key != getattr(self, "_ali_coin_notice_key", None):
            self._ali_coin_notice_key = key
            self.talk(f"阿离古币：{'、'.join(coins)} → {ali.ENGINE}（不是直接给公孙离）；{reason}")

    def _ali_use_coin_on_empress(self, frame, cards, readable):
        """Spend expiring coins on the Empress, or Yuanfang if she's not on the board."""
        if not self.execute or getattr(frame,"state",None)!=STATE_PREP or not readable:
            return False
        stamp=getattr(frame,"capture_stamp",None)
        if stamp is None:
            return False
        coins={name:[] for name in ali.COINS}
        for card in cards:
            name=ali.name(_display_name(card))
            if (name in coins and card.get("catalog_exact") and not card.get("target_stale")
                    and _category(card)=="效果牌" and action_regions.card_bounds(card) is not None):
                coins[name].append(card)
        pending=self._ali_coin_pending
        if pending is not None:
            name,before,old_stamp,started,round_no=pending
            if round_no!=self.rounds:
                self._ali_coin_pending=None
            elif (stamp>old_stamp and len(coins[name])==before-1
                  and self._ali_ready_bench_clear(frame,cards)):
                self._ali_coin_pending=None
                wa.record_action_result(f"使用 {name}",True,"下一帧同名古币少一张")
            elif (stamp>old_stamp and self._ali_ready_bench_clear(frame,cards)) or time.monotonic()-started>=.75:
                self._ali_coin_pending=None
                self._block(f"阿离投币{name}",4.0)
                self.talk(f"阿离：{name}下一帧未确认消耗，跳过该牌，其他动作继续")
            else:
                return False  # unrelated prep actions can still run
        if not any(coins.values()) or self.watch_deploy:
            return False
        if any(t.get("名称")=="多彩古币" for t in self.board.talents):
            return False  # game restricts these coins to non-Heluo heroes
        heroes={ali.name(h.name):h for h in self.board.heroes.values()}
        target=heroes.get(ali.ENGINE) or heroes.get(ali.COINER)
        if target is None:
            return False
        name=next((n for n in ("精致古币","古币","破损古币") if coins[n]
                   and not self._blocked(f"阿离投币{n}")),None)
        if name is None:
            return False
        row,col=target.cell
        point=wa.cell_center(self.config,row,col)
        if self.use_bench_card(frame,coins[name][0],name,point):
            self._ali_coin_pending=(name,len(coins[name]),stamp,time.monotonic(),self.rounds)
            self.talk(f"阿离：{name} → {target.name}（记录位置第{row}排第{col}列）")
            return True
        return False

    def _ali_confirmation(self, tier):
        """仅采纳本次启动后、当前回合和等级下新写入的一次性确认。"""
        path = getattr(self, "ali_confirm_path", None)
        if not path:
            return {}
        try:
            stamp = path.stat().st_mtime_ns
            if stamp <= self.ali_confirm_after or not 0 <= time.time_ns() - stamp <= 15_000_000_000:
                return {}
            data = json.loads(path.read_text(encoding="utf-8"))
            if path.stat().st_mtime_ns != stamp:
                return {}
        except (OSError, ValueError):
            return {}
        if (not isinstance(data, dict) or not ali.known_int(data.get("round"))
                or not ali.known_int(data.get("tier")) or data["round"] != self.rounds
                or data["tier"] != tier):
            return {}
        return dict(data, stamp=stamp)

    def _ali_note_yuanfang_used(self, stamp, method):
        if not lineups.ali_mode or not self.execute or stamp in self._ali_yuanfang_used:
            return
        self._ali_yuanfang_used.add(stamp)
        count = len(self._ali_yuanfang_used)
        self.talk(f"阿离：李元芳已用 {count}/4 张（{method}）")
        wa.record_action_result("使用 李元芳",True,f"{method}，本局累计 {count} 张")

    @staticmethod
    def _ali_seen_hero(card):
        if (card.get("catalog_exact") and not card.get("special_card")
                and not card.get("target_stale") and action_regions.card_bounds(card) is not None):
            return ali.name(_hero_name(card)) if _hero_name(card) else None
        return None

    def _ali_hero_copies(self, cards, name):
        return sum(self._ali_seen_hero(c) == ali.name(name) for c in cards)

    def _ali_shop_cap(self, hero):
        if hero == ali.CARRY:
            return None  # 四张是升五级的统计门槛，不是公孙离的购买上限
        cap = ali.SHOP_CAPS.get(hero)
        return (ali.SHOP_GOAL_COPIES if cap is None and hero in ali.SHOP_LEVEL_GOALS.get(self.level, ())
                else cap)

    def _ali_shop_allowed(self, raw, cards=()):
        if not s2_catalog.current_shop_identity(raw):
            return False
        hero=ali.name(raw)
        cap=self._ali_shop_cap(hero)
        if cap is None:
            return True
        confirmed = self._ali_stage_purchases(self.level).get(hero, ())
        if not self._ali_count_known or max(self._ali_shop_claims.get(hero,0),len(confirmed))>=cap:
            return False
        if hero == ali.OPENER and (self._ali_opener_bought or hero in self.board.heroes
                                    or self._ali_hero_copies(cards, hero)):
            return False
        return hero != ali.COINER or len(self._ali_counted_purchases) < cap

    def _ali_claim_shop_purchase(self, raw):
        hero=ali.name(raw)
        if self.execute and hero != ali.CARRY and (hero in ali.SHOP_CAPS or hero in ali.SHOP_LEVEL_GOALS[4]):
            confirmed = self._ali_stage_purchases(self.level).get(hero, ())
            used=max(self._ali_shop_claims.get(hero,0),len(confirmed))+1
            self._ali_shop_claims[hero]=used
            cap=self._ali_shop_cap(hero)
            if cap is not None:
                self.talk(f"阿离商店限购：{hero} 已占用 {used}/{cap} 张")

    def _ali_pick_shop(self, rows, energy, *, cards=(), returned=False, priority=None):
        def bounded(row):
            return (frame_guard.xyxy(row.get("bbox_xyxy_norm")) is not None and
                    frame_guard.xyxy(row.get("title_bbox_xyxy_norm")) is not None) if returned else (
                    action_regions.card_bounds(row) is not None)
        return ali.must_buy_offer([r for r in rows if bounded(r)],must_heroes() if priority is None else priority,energy,
                                  lambda n:self._ali_shop_allowed(n,cards),returned=returned)

    def _ali_yuanfang_closed(self, cards=()):
        return (not getattr(self,"_ali_count_known",False)
                or len(self._ali_counted_purchases) >= 4
                or len(self._ali_yuanfang_used) + self._exact_bench_count(cards,ali.COINER) >= 4)

    def _ali_follow_confirmed_fusion(self, frame, cards):
        pending = self._ali_fusion_pending
        if pending is None:
            return False
        round_no, stamp, before, started = pending
        if self.rounds != round_no or time.monotonic()-started > 3.0:
            self._ali_fusion_pending = None
            return False
        if getattr(frame,"capture_stamp",stamp) <= stamp:
            return True
        if (all(_name(c) and not c.get("target_stale") for c in cards)
                and self._exact_bench_count(cards,ali.COINER) == before-1
                and ali.COINER in self.board.heroes):
            self._ali_note_yuanfang_used(stamp,"合成确认")
            self._ali_fusion_pending = None
            return False
        return True

    def _ali_stage_purchases(self, level):
        if level == 2:
            return self._ali_two_book_purchases
        if level == 3:
            return self._ali_three_book_purchases
        if level == 4:
            return {ali.CARRY:self._ali_carry_purchases,
                    **self._ali_two_book_purchases, **self._ali_three_book_purchases}
        return {}

    def _ali_book_goal_met(self, level):
        if level == 1:
            return len(self._ali_counted_purchases) >= ali.SHOP_GOAL_COPIES
        needed = ali.SHOP_GOAL_HEROES.get(level)
        return needed is not None and sum(
            len(confirmed) >= ali.SHOP_GOAL_COPIES
            for confirmed in self._ali_stage_purchases(level).values()
        ) >= needed

    def _ali_upgrade_due(self, level):
        # 五级仍可搜牌；升级按钮确实可用且余额足够时，优先升六级。
        return level == 5 or self._ali_book_goal_met(level)

    def _ali_four_card_progression(self, frame, observed, cards, *, upgrade_only=False):
        """Live upgrade path uses confirmed purchases; legacy replay remains callable."""
        from wanxiangqi.ali_battle_reward import AfterBattle, shop_row

        if self.fixed_level or (not upgrade_only and len(self._ali_yuanfang_used) < 4):
            return None
        if upgrade_only and not self._ali_upgrade_due(self.level) and self._ali_upgrade_sent is None:
            return None
        if getattr(frame,"state",None) != STATE_PREP:
            return False
        scene = Scene(frame.round,frame.state,frame.screen,frame.rule,frame.visual_vote)
        if not _ali_battlefield_board(scene):
            return False
        level_hint = 2 if 2 in (observed.level,self.level) else (observed.level or self.level)
        read_shop = not upgrade_only and (level_hint == 2 or getattr(observed,"shop_open",False))
        if upgrade_only and isinstance(observed,BoardFrameData):
            # These fields already belong to this frame; never request a new full snapshot.
            data = {"upgrade":observed.upgrade}
            level, energy = observed.level, observed.energy
        else:
            data = self.ali_battlefield_reader(frame.view,scene,include_shop=read_shop)
            if data["state"].get("phase") == STATE_BATTLE:
                return False
            level, energy = data.get("level") or observed.level, data.get("energy")
        stamp = frame.capture_stamp
        if self._ali_upgrade_sent is not None:
            previous, sent_at = self._ali_upgrade_sent
            if stamp <= sent_at or level is None or level <= previous:
                timing.note_wait("升级待后续画面确认；其他备战动作可继续")
                return None
            if self.execute:
                wa.record_action_result("升级",True,f"棋手等级 {previous} → {level}")
            self._ali_upgrade_sent = None
        if (level == 1 and not upgrade_only) or (upgrade_only and self._ali_upgrade_due(level)):
            if upgrade_only:
                energy = self._limit_purchase_energy(energy)
            item = data.get("upgrade") or {}
            cost = item.get("cost_energy")
            box = frame_guard.xyxy(item.get("bbox_xyxy_norm"))
            if (item.get("kind") != "visible" or item.get("sufficient_energy") is not True
                    or type(cost) is not int or type(energy) is not int or not 0 < cost <= energy or not box):
                return False
            if self.click(frame,action_regions.target_center(box),"升级",target_bbox=box):
                self._ali_upgrade_sent = (level,stamp)
                if upgrade_only and self.execute:
                    self._fast_energy_ceiling = (self.rounds, energy-cost)
                if level in ali.SHOP_LEVEL_GOALS:
                    done = "、".join("武则天" if hero == ali.ENGINE else hero
                                     for hero,confirmed in self._ali_stage_purchases(level).items()
                                     if len(confirmed) >= ali.SHOP_GOAL_COPIES)
                    reason = f"已确认{done}满四张"
                elif level == 5:
                    reason = "五级已可升级"
                else:
                    reason = "已确认买到四张李元芳" if upgrade_only else "已用满四张李元芳"
                self.talk(f"阿离：{reason}，点击升到 {level+1} 级（{cost} 能量）")
                return True
            return False
        if upgrade_only:
            if level is not None:
                self.level = level
            return None
        if level != 2:
            return None if level is not None else False
        if not read_shop:
            self.level=2
            return None  # let ordinary actions continue on this frame
        targets = (ali.ENGINE,ali.CARRY,ali.TANK)
        shop = data["shop"]
        buy = self._ali_core_buy
        if buy is not None:
            raw, before, sent_at = buy
            if stamp <= sent_at or self._ali_hero_copies(cards,raw) <= before:
                timing.note_wait(f"购买 {raw} 待备战席确认；其他牌可继续")
                return None
            self._ali_core_buy = None
            if self.execute:
                self._note_ali_purchase({"name":raw,"started_at":sent_at})
                wa.record_action_result(f"购买 {raw}",True,"二级找牌，备战席同名牌增加")
        task = self._ali_core_search
        if task is not None and task.stage == "refresh_wait":
            if not task.refresh_confirmed(shop,stamp):
                return False
            if self.execute:
                wa.record_action_result("刷新商店",True,"阿离二级找牌：免费次数减少，商店已换牌")
        owned = {ali.name(n) for n in self.board.heroes}
        owned.update(n for c in cards if (n:=self._ali_seen_hero(c)))
        missing = [name for name in targets if name not in owned and self._ali_shop_allowed(name,cards)]
        if shop["state"] == "closed":
            return self.expand_shop(frame) if missing else None
        if shop["state"] != "open":
            return False
        slots = shop.get("slots") or ()
        offer = self._ali_pick_shop([r for r in slots if ali.name(r.get("name")) != ali.COINER],
                                    energy,cards=cards,returned=True)
        if offer is not None:
            raw=offer["name"]
            if self._ali_click_returned_shop_card(frame,offer,raw):
                self._ali_core_buy = (raw,self._ali_hero_copies(cards,raw),stamp)
                return True
            return False
        if not missing or any(ali.name(r.get("name")) in missing for r in slots):
            return None  # never reroll an already-visible target
        row, ref = shop_row(shop), shop.get("refresh") or {}
        remaining = ref.get("remaining")
        box = frame_guard.xyxy(ref.get("bbox_xyxy_norm"))
        if (not row or shop.get("locked") is not False or ref.get("kind") != "free"
                or ref.get("cost_energy") != 0 or type(remaining) is not int or remaining <= 0 or box is None):
            return None
        if task is not None and task.stage == "end":
            return None  # no retry when a previously sent reroll couldn't be confirmed
        if self.click(frame,action_regions.target_center(box),"刷新商店",target_bbox=box):
            if task is None:
                task = self._ali_core_search = AfterBattle(self.rounds,stamp,stage="shop")
            task.refresh_sent(remaining,row,stamp)
            return True
        return False

    def _ali_targetless_specials(self,frame,cards, *, allow_ocr=True):
        """Only exact manifest-backed 翩跹舞步 hand cards, never the gray skill icon."""
        expected={"92001","92002","92003","92004","92010"}
        found=[]
        read={}
        candidates={}
        for i,c in enumerate(cards):
            box=action_regions.card_bounds(c)
            if (box is None or c.get("disabled") or c.get("target_stale")
                    or c.get("geometry_kind")=="secret"):
                continue
            raw=str(c.get("text") or "").strip()
            identity=str((c.get("special_card") or {}).get("name") or raw).strip()
            item=special_card_exact(identity,"bench") if identity else None
            if (item and item.get("player_id")=="player-ali" and item.get("raw_id") in expected
                    and item.get("use_target_mode")=="none"):
                found.append((item,c))
                continue
            if c.get("catalog_exact") or not allow_ocr or not isinstance(frame.view,Image.Image):
                continue
            x,y,X,Y=box
            w,h=frame.view.size
            # Gold card has a dark title; the default bench name reader
            # optimizes for white lettering and can miss it entirely.
            patch=frame.view.crop((round(x*w),round((y+.78*(Y-y))*h),round(X*w),round(Y*h))).convert("RGB")
            if min(patch.size)<9:
                continue
            a=np.asarray(patch,dtype=np.int16)
            red,green,blue=a.transpose(2,0,1)
            gold=(red>=150)&(green>=100)&(red-blue>=32)&(green-blue>=17)
            if float(gold.mean())<.23:
                continue
            key=f"ali_special_{i}"
            candidates[key]=c
            read[key]=patch.resize((patch.width*3,patch.height*3))
        if read:
            try:
                observed=wa.read_visible_texts(read,cjk_only=False,dedupe=True)
            except (RuntimeError,ValueError,OSError):
                observed={}
            for key,card in candidates.items():
                options=[special_card_exact(row[0],"bench") for row in observed.get(key,()) if row]
                options=[r for r in options if r and r.get("player_id")=="player-ali"
                         and r.get("raw_id") in expected and r.get("use_target_mode")=="none"]
                if len(options)==1:
                    found.append((options[0],card))
        return found

    def _ali_resolve_targetless_bench(self,frame,cards, *, allow_ocr=True):
        """Label exact same-frame special cards before publishing actionable slots."""
        found=self._ali_targetless_specials(frame,cards,allow_ocr=allow_ocr)
        for row,card in found:
            if card.get("text")!=row["name"]:
                card["text"]=row["name"]
                card["match_name"]=row["name"]
        return found

    def _ali_use_targetless_special(self,frame,cards, *, direct=False):
        if frame.state != STATE_PREP or getattr(frame,"screen",None):
            return False
        found=getattr(frame,"_ali_targetless_cards",None)
        if found is None:
            found=self._ali_resolve_targetless_bench(frame,cards,allow_ocr=not direct)
            # Legacy preparation may already have published the initial bench.
            # Republish only a precisely confirmed card at its existing slot/bounds.
            for row,card in found:
                slot=card.get("target_id")
                bbox=action_regions.card_bounds(card)
                before=action_regions.targets(frame).get(slot)
                if (slot and slot.startswith("bench.") and before is not None
                        and bbox==before["bbox"] and not before["actionable"]):
                    action_regions.publish(frame,slot,bbox,label=row["name"],actionable=True)
        held=getattr(self,"_ali_special_pending",None)
        stamp=getattr(frame,"capture_stamp",0.)
        blocked=self._ali_special_blocked
        if held:
            name,before,sent_at,deadline=held
            if stamp<=sent_at:
                return not direct
            if sum(r["name"]==name for r,_ in found)<before:
                self._ali_special_pending=None
                if self.execute:
                    wa.record_action_result(f"使用 {name}",True,"当前备战席上同名特技牌减少")
                return not direct
            clear = getattr(frame,"_board_bench_readable",True) and self._ali_ready_bench_clear(frame,cards)
            if not clear and time.monotonic()<deadline:
                return not direct
            self._ali_special_pending=None
            blocked.add(name)  # don't keep dragging a card whose result is unclear
        for row,card in found:
            name=row["name"]
            retry=f"阿离特技{name}"
            if name in blocked or self._blocked(retry):
                continue
            try:
                sent=self.use_bench_card(frame,card,name)
            except frame_guard.ActionCancelled as exc:
                self._block(retry,2.0)
                self.talk(f"阿离：{name}未发出，其他动作继续：{exc}")
                if getattr(frame.view,"_wxq_consumed_frame",False):
                    return True
                continue
            if sent:
                before=sum(r["name"]==name for r,_ in found)
                self._ali_special_pending=(name,before,stamp,time.monotonic()+.75)
                self.talk(f"阿离：使用无指定对象特技 {name}")
                return True
            return bool(getattr(frame.view,"_wxq_consumed_frame",False))
        return False

    def _ali_maple_allowed(self, hero):
        # If attached mid-match, prior applications are unknown. Don't risk
        # duplicating them after a restart.
        return bool(hero and self._ali_maple_history_known and ali.name(hero) not in self._ali_maple_targets)

    def _ali_give_maple(self, frame, source, hero, point):
        if point is None or not self._ali_maple_allowed(hero):
            return False
        sent = self.use_bench_card(frame,source,"枫叶舞",point)
        if sent:
            # Remember dispatch immediately, even if rendering/OCR still sees
            # the card. The latch is shared by opening and all later branches.
            self._ali_maple_targets.add(ali.name(hero))
            self.talk(f"阿离：枫叶舞已拖给 {hero}，本局不再对他尝试")
        return sent

    def _ali_yuanfang_field_target(self, frame):
        """Bind only a confirmed Yuanfang portrait to the adjacent in-cell body."""
        portrait = ali_observation.yuanfang_field_portrait(frame.view)
        if portrait is None:
            return None
        candidate = (portrait[0]+.033,portrait[1]+.079)
        cell = next(((row,col) for row in range(1,5) for col in range(1,8)
                     if frame_guard.contains(frame_guard.from_xywh(wa.cell_rect(self.config,row,col)),candidate)),None)
        if cell is None or any(h.cell == cell and ali.name(h.name) != ali.COINER
                               for h in self.board.heroes.values()):
            return None
        box = frame_guard.from_xywh(wa.cell_rect(self.config,*cell))
        return (cell,candidate) if action_regions.board_cell(self.config,candidate) == box else None

    def _ali_bounded_hero_drop(self, frame, hero, center):
        """Use the recorded cell centre; never re-locate an already recorded hero."""
        cell = self.board.cell_of(hero)
        if cell is None or any(n != hero and h.cell == cell for n,h in self.board.heroes.items()):
            return None
        if any(n == hero for n,_ in self.watch_deploy):
            return None
        return wa.cell_center(self.config,*cell)

    def _ali_field_at_capacity(self, tier):
        """Compare tracked occupied cells with the fixed cap for this player level."""
        cap=ali_observation.BASE_FIELD_CAPACITY.get(tier)
        return cap is not None and len(self.board.occupied())>=cap

    def _ali_carry_neighbor(self,frame,carry=None):
        """Use the recorded Yuanfang cell; do not infer a different unit or displace one."""
        yuanfang=self.board.heroes.get(ali.COINER)
        if yuanfang is None:
            return None
        row,col=yuanfang.cell
        if carry is not None and carry.cell[0]==row and abs(carry.cell[1]-col)==1:
            return None
        for candidate in ((row,col+1),(row,col-1)):
            if 1<=candidate[1]<=7 and candidate not in self.board.occupied():
                return candidate
        return None

    def _ali_carry_formation_step(self,frame):
        if (not self.execute or getattr(frame,"state",None)!=STATE_PREP
                or getattr(frame,"capture_stamp",None) is None or not isinstance(frame.view,Image.Image)
                or self.watch_deploy):
            return False
        carry=self.board.heroes.get(ali.CARRY)
        if carry is None:
            self._ali_carry_move=None
            return False
        if self._ali_carry_move_round==self.rounds:
            return False
        candidate=self._ali_carry_neighbor(frame,carry)
        if candidate is None:
            return False
        source=carry.cell
        start=self._ali_bounded_hero_drop(frame,carry.name,wa.cell_center(self.config,*source))
        end=wa.cell_center(self.config,*candidate)
        source_box=frame_guard.from_xywh(wa.cell_rect(self.config,*source))
        end_box=frame_guard.from_xywh(wa.cell_rect(self.config,*candidate))
        if (start is None or action_regions.board_cell(self.config,start)!=source_box
                or action_regions.board_cell(self.config,end)!=end_box):
            return False
        if act.drag(frame.rect,start,end,"公孙离移到李元芳旁边",execute=True,owner=self.owner,
                    frame=frame,target_boxes=(source_box,end_box)):
            carry.row,carry.column=candidate
            self.board.save(BOARD_STATE_PATH,self.rounds)
            self._ali_carry_move=None
            self._ali_carry_move_round=self.rounds
            self.talk(f"阿离：公孙离已按记录移到第{candidate[0]}排第{candidate[1]}列，紧邻李元芳")
            return True
        return False

    def _ali_sell_tracked_hero(self, frame, hero, energy):
        """Sell from the recorded seat center without re-identifying the hero."""
        if (not self.execute or getattr(frame,"state",None)!=STATE_PREP
                or not isinstance(frame.view,Image.Image) or self._ali_field_sale is not None
                or self._ali_sale_failed_round.get(hero.name)==self.rounds
                or getattr(frame,"capture_stamp",None) is None
                or type(energy) is not int
                or (ali.name(hero.name)!=ali.OPENER and not self._is_catalog_hero(hero.name))):
            return False
        cell = self.board.cell_of(hero.name)
        if cell is None:
            return False
        start = wa.cell_center(self.config,*cell)
        source = frame_guard.from_xywh(wa.cell_rect(self.config,*cell))
        zones,y = wa.sell_zones(frame.view)
        _,x = min(zones,key=lambda zone: abs(zone[1]-start[0]))
        destination=(x-.022,y-.024,x+.022,y+.024)
        sent = act.drag(frame.rect,start,(x,y),f"出售 {hero.name}",execute=True,
                        owner=self.owner,frame=frame,target_boxes=(source,destination))
        if sent:
            self._ali_field_sale=(hero.name,cell,frame.capture_stamp,energy,time.monotonic(),self.rounds)
            self.talk(f"阿离：按棋盘记录第{cell[0]}排第{cell[1]}列发出出售 {hero.name}")
        return sent

    def _ali_settle_field_sale(self, frame, energy):
        pending=self._ali_field_sale
        if pending is None:
            return
        name,cell,stamp,before,started,round_no=pending
        current=getattr(frame,"capture_stamp",None)
        if current is None or current<=stamp:
            return
        if round_no != self.rounds:
            self._ali_field_sale=None
            return
        # A same-round energy receipt is the sale evidence. No blood-bar check.
        if type(before) is int and type(energy) is int and energy>before:
            self.board.remove(name)
            self.board.save(BOARD_STATE_PATH,self.rounds)
            self._ali_field_sale=None
            self.talk(f"阿离：已确认出售 {name}")
        else:
            # This is already a later same-round frame. A missing receipt
            # must not stall the entire board for 2.5 seconds.
            self._ali_field_sale=None
            self._block(f"阿离出售{name}",5.0)
            self._ali_sale_failed_round[name]=self.rounds
            self.talk(f"阿离：出售 {name} 下一帧未确认，本回合跳过，其他动作继续")

    def _ali_click_returned_shop_card(self, frame, row, name):
        if not self._ali_shop_allowed(name):
            return False
        box = frame_guard.xyxy(row.get("bbox_xyxy_norm"))
        title = frame_guard.xyxy(row.get("title_bbox_xyxy_norm"))
        if box is None or title is None:
            return False
        action_regions.publish_cards(frame,"shop",[{
            "slot":row["slot"],"name":name,"bbox_xyxy_normalized":box,
            "name_bbox_xyxy_normalized":title,
        }])
        sent=self.click(frame,action_regions.target_center(box),f"购买 {name}",
                        target_bbox=box,exact_center=True)
        if sent:
            self._ali_claim_shop_purchase(name)
        return sent

    def _ali_observe_battle(self, frame):
        from wanxiangqi.ali_battle_reward import AfterBattle, heroes

        if getattr(frame,"round",None) is None or frame.round < 1:
            return
        scene = Scene(frame.round,frame.state,frame.screen,frame.rule,frame.visual_vote)
        if frame.state != STATE_BATTLE or not _ali_battlefield_board(scene):
            return
        task = getattr(self,"_ali_after_battle",None)
        if task is None or task.battle_round != frame.round:
            self._ali_after_battle = task = AfterBattle(frame.round,frame.capture_stamp)
        if (task.baseline is not None or task.stage != "detect"
                or frame.capture_stamp - task.start > 2.5 or self.pending_buys or self.watch_deploy):
            return
        observed = getattr(frame,"board_data",None)
        if observed is not None:
            from collections import Counter
            cards = list(observed.bench_cards)
            counts = (Counter(n for c in cards if (n:=self._ali_seen_hero(c)))
                      if observed.bench_readable and self._ali_ready_bench_clear(frame,cards) else None)
            task.sample(counts,frame.capture_stamp)
            return
        data = getattr(frame,"_ali_worker_battle",None)
        if data is None:
            data = self.ali_battlefield_reader(frame.view,scene,include_shop=False)
        task.sample(heroes(data["bench"]),frame.capture_stamp)

    def _ali_reward_prep(self, frame, *, deployment_only=False):
        """Return True when the reward branch owns this frame, even while waiting."""
        from wanxiangqi.ali_battle_reward import heroes, shop_row

        task = getattr(self,"_ali_after_battle",None)
        if task is None or task.stage == "end":
            return False
        if deployment_only and task.stage not in {"detect", "deploy"}:
            return False
        if frame.round != task.battle_round+1:
            if frame.round is not None and frame.round != task.battle_round:
                task.stage = "end"
            return False
        scene = Scene(frame.round,frame.state,frame.screen,frame.rule,frame.visual_vote)
        if frame.state != STATE_PREP or not _ali_battlefield_board(scene):
            return True
        if getattr(frame.view,"_wxq_consumed_frame",False) or frame.capture_stamp <= task.sent_stamp:
            return True
        if self.pending_buys or self.refresh_pending:
            task.stage = "end"  # intervening actions make causal attribution impossible
            return False
        data = self.ali_battlefield_reader(frame.view,scene,include_shop=task.stage in ("shop","refresh_wait"))
        if data["state"].get("phase") == STATE_BATTLE:
            return True
        bench = data["bench"]
        census = heroes(bench)
        if task.stage == "detect":
            task.identify(census,frame.capture_stamp)
            if task.stage != "deploy":
                return not deployment_only and task.stage != "end"
        name = task.candidate
        if task.stage == "deploy":
            if name in self.board.heroes or self._deploy_position_skipped(name):
                task.stage="end"
                return False  # no forcing a merge and no indefinitely blocking the shop
            if census is None or census[name] != 1 or self.watch_deploy:
                return True
            slot = next((r for r in bench["slots"] if r.get("name") == name
                         and r.get("category") == "hero"),None)
            box = frame_guard.xyxy(slot.get("bbox_xyxy_norm")) if slot else None
            if box is None:
                return True
            centre = action_regions.target_center(box)
            if not frame_guard.contains(box,(centre[0],wa.hand_click_y(self.config))):
                return True
            source = {"text":name,"centre":centre[0]*frame.view.width,
                      "bbox_xyxy_normalized":box,"catalog_exact":True,
                      "match":{"category":"英雄","item":{"name":name}}}
            if self.deploy_hero(frame,source,name,deploy_cells().get(name),
                                bench_snapshot=tuple(c.get("name") or "" for c in bench["slots"])):
                task.stage,task.sent_stamp = "shop",frame.capture_stamp
                self.talk(f"阿离：战斗后新增英雄 {name}，优先上阵")
            return True
        if task.stage == "deploy_wait":
            self._settle_deploy_watch(frame,None)
            if self.watch_deploy:
                return True
            if name not in self.board.heroes:  # watcher rolled back
                task.stage = "end" if self._deploy_position_skipped(name) else "deploy"
                return task.stage != "end"
            if census is None or census[name]:
                return True
            task.stage = "shop"
            return True  # open/read shop starting on the next screenshot
        if task.stage == "buy_wait":
            raw=task.buy_name
            if census is not None and sum(k for n,k in census.items() if ali.name(n)==ali.name(raw)) > task.buy_before:
                if self.execute:
                    self._note_ali_purchase({"name":raw,"started_at":task.sent_stamp})
                    wa.record_action_result(f"购买 {raw}",True,"奖励英雄先上阵，备战席下一帧确认新买牌")
                task.stage = "end" if ali.name(raw)==ali.COINER else "shop"
                return True
            timing.note_wait(f"购买 {raw} 待备战席确认；其他动作可继续")
            return False
        if self.watch_deploy:
            self._settle_ali_deploy(frame)
        shop = data["shop"]
        if task.stage == "refresh_wait":
            if not task.refresh_confirmed(shop,frame.capture_stamp):
                return True
            if self.execute:
                wa.record_action_result("刷新商店",True,"阿离找李元芳：免费次数已减少，商店已换牌")
        assert task.stage == "shop"
        if shop["state"] == "closed":
            self.expand_shop(frame)
            return True
        if shop["state"] != "open":
            return True
        rows = shop.get("slots") or ()
        energy=data.get("energy")
        coin_allowed=(self._ali_shop_allowed(ali.COINER)
                       and not getattr(self,"_ali_heluo_banned",False)
                       and (census is None or len(self._ali_yuanfang_used)+census[ali.COINER]<4))
        offers=[r for r in rows if ali.name(r.get("name")) != ali.COINER or coin_allowed]
        offer=self._ali_pick_shop(offers,energy,returned=True)
        if offer is None and coin_allowed:
            offer=next((r for r in offers if r.get("name")==ali.COINER
                        and r.get("kind")=="英雄" and r.get("state")=="recognized"),None)
        if offer is None and not coin_allowed:
            task.stage="end"
            return True
        if offer is None:
            row = shop_row(shop)
            if row is None:
                return True  # unknown slots might already contain 李元芳
            refresh = shop.get("refresh") or {}
            count = refresh.get("remaining")
            if (shop.get("locked") is not False or refresh.get("kind") != "free"
                    or type(count) is not int or count <= 0 or refresh.get("cost_energy") != 0):
                task.stage = "end"
                return True
            box = frame_guard.xyxy(refresh.get("bbox_xyxy_norm"))
            if box and self.click(frame,action_regions.target_center(box),"刷新商店",target_bbox=box):
                task.refresh_sent(count,row,frame.capture_stamp)
                self.talk(f"阿离：没看到李元芳，免费刷新（刷新前剩余 {count} 次）")
            return True
        cost, energy = offer.get("price"),data.get("energy")
        if census is None or type(cost) is not int or type(energy) is not int:
            return True
        if not 0 < cost <= energy:
            task.stage = "end"
            return True
        raw=offer["name"]
        if self._ali_click_returned_shop_card(frame,offer,raw):
            task.stage,task.sent_stamp = "buy_wait",frame.capture_stamp
            task.buy_name=raw
            task.buy_before=sum(k for n,k in census.items() if ali.name(n)==ali.name(raw))
        return True

    def _ali_round_one(self, frame, observed=None, cards=None):
        from wanxiangqi.ali_opening import HEROES, MAPLE, Move, Opening

        scene = Scene(frame.round, frame.state, frame.screen, frame.rule, frame.visual_vote)
        if frame.round != 1 or frame.state != STATE_PREP or not _ali_battlefield_board(scene):
            return False
        if not (frame.visual_vote.get("prep_controls_verified") or _prep_button_visible(frame.view)):
            return False  # clover-negative is not on its own proof that actions are available
        machine = getattr(self, "_ali_opening", None)
        if machine is None:
            self._ali_opening = machine = Opening()
        if machine.launched or getattr(frame.view, "_wxq_consumed_frame", False):
            return False
        if cancel_ready_button(frame.view) is not None:
            machine.launched = True
            return False

        if self.watch_deploy:
            self._settle_ali_deploy(frame)
            if self.watch_deploy:
                return False
            if machine.waiting and machine.waiting[0].kind == "deploy":
                target = machine.waiting[0].name
                if target not in self.board.heroes:
                    machine.waiting = None
        if self.pending_buys or self.refresh_pending:
            return False
        identified = self.ali_battlefield_reader(frame.view, scene)
        if (identified["state"].get("phase") == STATE_BATTLE or
                identified["state"].get("round") != 1):
            return False
        bench_view = identified["bench"]
        rows = bench_view.get("slots")
        complete = (bench_view.get("state") in ("confirmed","empty") and
                    isinstance(rows,list) and bench_view.get("slot_count") == len(rows))
        bench = {}
        # Most first-round frames already have bench geometry and identities
        # from the new engine. Only the special Maple icon needs the old probe.
        if cards is None:
            wants_maple = "桑启" in self.board.heroes and not machine.maple_done
            cards = (_bench_cards_from_pipeline(frame) or []) if wants_maple else []
        known_maple = next((c for c in cards if c.get("ali_maple_verified") and _name(c) == MAPLE
                             and action_regions.card_bounds(c) is not None), None)
        if known_maple is not None:
            bench[MAPLE] = known_maple
        # Take both name and full range from the battlefield result; keep the
        # existing distinct Maple verifier for the detachable special card.
        for row in rows or ():
            name = row.get("name")
            box = frame_guard.xyxy(row.get("bbox_xyxy_norm"))
            if (row.get("state") != "recognized" or not name):
                # A geometrically confirmed independent secret slot cannot hide
                # a hero; its unreadable icon must not block buying hero cards.
                if row.get("category") == "secret" and box is not None:
                    if machine.waiting and machine.waiting[0].kind == "maple":
                        # A hidden icon in the old slot is not evidence the drag applied.
                        previous = action_regions.card_bounds(machine.waiting[0].row)
                        if previous is None or frame_guard.contains(box,action_regions.target_center(previous)):
                            complete = False
                    continue
                maple_box = action_regions.card_bounds(known_maple) if known_maple else None
                if not (box and maple_box and frame_guard.contains(
                        box, action_regions.target_center(maple_box))):
                    complete = False
                continue
            if (name not in HEROES or row.get("category") != "hero"
                    or row.get("disabled") or box is None or name in bench):
                continue
            centre = action_regions.target_center(box)
            if not frame_guard.contains(box,(centre[0], wa.hand_click_y(self.config))):
                complete = False
                continue
            bench[name] = {"text":name,"centre":centre[0]*frame.view.width,
                           "bbox_xyxy_normalized":box,"catalog_exact":True,
                           "match":{"category":"英雄","item":{"name":name}}}

        if (observed is not None and observed.bench_readable and
                isinstance(rows,list) and len(cards) > len(rows)):
            complete = False
        shop, energy = identified["shop"], identified["energy"]
        on_board = {n for n in HEROES if n in self.board.heroes}
        if "桑启" in on_board and not self._ali_maple_allowed("桑启"):
            waiting = machine.waiting
            if waiting and waiting[0].kind == "maple":
                if frame.capture_stamp > machine.last_stamp and (MAPLE in bench or not complete):
                    # At most one send to this hero. Ambiguous visual feedback
                    # must not prevent proceeding with the rest of the opening.
                    machine.waiting = None
                    machine.maple_done = True
            elif waiting is None:
                machine.maple_done = True
        from collections import Counter
        counts=Counter(r["name"] for r in (rows or ())
                       if r.get("state")=="recognized" and r.get("category")=="hero" and r.get("name"))
        move, confirmed = machine.plan(shop=shop, energy=energy, bench=bench, on_board=on_board,
                                       bench_clean=complete, stamp=frame.capture_stamp,bench_counts=counts,
                                       can_buy=lambda n: self._ali_shop_allowed(n))
        if (shop["state"]=="open" and complete and not machine.waiting
                and (not machine.shopping_done or (move is not None and move.kind == "fight"))
                and not machine.launched and (machine.last_stamp is None or frame.capture_stamp>machine.last_stamp)):
            budget=energy
            if type(energy) is int and machine.energy_ceiling is not None:
                budget=min(energy,machine.energy_ceiling)
            row=self._ali_pick_shop(shop.get("slots") or (),budget,returned=True)
            if row is not None:
                move=Move("buy",row["name"],row)
        if confirmed and self.execute:
            label = {"buy":"购买", "refresh":"刷新商店", "deploy":"上阵", "maple":"拖拽"}[confirmed.kind]
            wa.record_action_result(f"{label} {confirmed.name}".strip(),True,"阿离首回合：后续帧确认")
            if confirmed.kind == "buy":
                self._note_ali_purchase({"name":confirmed.name,"started_at":machine.last_stamp})

        if move is None:
            state_key = (shop["state"], identified["energy"], bench_view["state"],
                         "待动作确认" if machine.waiting else "等待清晰识别")
            if state_key != getattr(self,"_ali_opening_wait_key",None):
                self._ali_opening_wait_key = state_key
                self.talk(f"阿离首回合等待：商店={state_key[0]}，能量={state_key[1]}，"
                          f"备战席={state_key[2]}，{state_key[3]}")
            return False
        self._ali_opening_wait_key = None
        name, row = move.name, move.row
        try:
            if move.kind == "open":
                # Same frame's confirmed button evidence overrides an unknown
                # legacy scene vote; expand_shop still performs all target checks.
                frame.shop_is_open = False
                sent = self.expand_shop(frame)
            elif move.kind == "buy":
                sent = self._ali_click_returned_shop_card(frame,row,name)
            elif move.kind == "refresh":
                box = frame_guard.xyxy(row.get("bbox_xyxy_norm"))
                sent = box is not None and self.click(frame,action_regions.target_center(box),
                                                      "刷新商店",target_bbox=box)
            elif move.kind == "deploy":
                sent = self.deploy_hero(frame,row,name,deploy_cells().get(name),
                                        bench_snapshot=tuple(r.get("name") or "" for r in (rows or ())))
            elif move.kind == "maple":
                opener = self.board.heroes["桑启"]
                point = self._ali_bounded_hero_drop(frame,opener.name,
                                                   wa.cell_center(self.config,*opener.cell))
                sent = self._ali_give_maple(frame,row,opener.name,point)
            else:
                # Opening's two starters are handled; apply the same shop,
                # deployment and equipment checks as every other prep round.
                observed = read_board_frame(frame, self.config, self.shop_slots())
                frame._ali_opening_finished = True
                frame._ali_opening_sold = machine.sold_slots
                return self._ali_prep(frame, observed, list(observed.bench_cards))
        except frame_guard.ActionCancelled as exc:
            self.talk(str(exc))
            return False
        if sent:
            machine.sent(move,frame.capture_stamp,shop=shop,energy=energy,bench_counts=counts)
            self.talk(f"阿离首回合：{move.kind} {name}".rstrip())
        return bool(sent)

    def _ali_ready_shop_clear(self, offers, energy, cards, *, priority=None):
        """Whether any recognized eligible card still warrants a purchase."""
        mandatory = {ali.name(n) for n in (must_heroes() if priority is None else priority)} | {ali.CARRY}
        for item in offers:
            name = ali.name(item["name"])
            if name not in mandatory or not self._ali_shop_allowed(name, cards):
                continue
            price = item.get("price")
            if not ali.known_int(price) or price <= 0 or not ali.known_int(energy) or price <= energy:
                return False
        return True

    @staticmethod
    def _ali_ready_bench_clear(frame, cards):
        # Stable output can omit a stale card; use the underlying frame to
        # distinguish a truly empty slot from a temporarily unreadable one.
        raw = getattr(frame, "_board_bench_cards", cards)
        return all(not c.get("target_stale") and (c.get("special_card")
                   or c.get("geometry_kind") == "secret"
                   or (_is_effect_pouch(_effect_use_name(c)) and action_regions.card_bounds(c) is not None)
                   or (c.get("catalog_exact") and _category(c))) for c in raw)

    def _ali_equip_from_bench(self, frame, hand):
        """Pick known bench equipment for the recorded, incomplete Carry slot."""
        gear_order=hand.items()
        if self._ali_carry_equipment_slot() is None:
            return None
        gear_order=sorted(gear_order,key=lambda row: row[0] not in ali.CARRY_GEAR)
        for name, source in gear_order:
            if (_category(source) != "装备" or self._blocked(name)
                    or action_regions.card_bounds(source) is None
                    or getattr(self, "_equipment_failed_round", {}).get(name) == self.rounds):
                continue
            hero, point = self.equip_target(source)
            if hero is None or point is None:
                continue
            item = (source.get("match") or {}).get("item") or {}
            if "direct_equip" not in source and ("relatedCards" in item or item.get("rawId") or item.get("raw_id")):
                source = dict(source, direct_equip=not wa.equipment_recipes(item))
            return name, source, hero, point
        return None

    @staticmethod
    def _ali_effect_count(cards, name):
        return sum(_effect_use_name(card) == name and card.get("catalog_exact")
                   and not card.get("target_stale") for card in cards)

    def _ali_settle_effect_receipts(self, frame, cards):
        """只用已读下一帧，不另截图、不等待、不给其他动作加锁。"""
        stamp = getattr(frame, "capture_stamp", None)
        for name, (round_no, source_stamp, before) in list(self._ali_effect_pending.items()):
            if round_no != self.rounds:
                self._ali_effect_pending.pop(name, None)
                continue
            if stamp is None or stamp <= source_stamp:
                continue
            self._ali_effect_pending.pop(name, None)
            if self._ali_effect_count(cards, name) >= before:
                self._ali_effect_failed_round[name] = round_no
                self.talk(f"阿离：{name} 未确认消耗，本回合不再尝试，继续其他动作")

    def _ali_try_bench_effect(self, frame, cards, *, only_names=None):
        """Use an identified Ali bench effect; dedicated coin and Maple routes stay separate."""
        if (getattr(frame,"state",None)!=STATE_PREP or getattr(self,"_effect_followup",None)
                or getattr(frame.view,"_wxq_consumed_frame",False)):
            return False
        self._ali_settle_effect_receipts(frame, cards)
        experience = {"研读会", "经典研读会"}
        for card in sorted(cards,key=lambda c:(_effect_use_name(c) not in experience, not _is_effect_pouch(_effect_use_name(c)))):
            name = _effect_use_name(card)
            if (only_names is not None and name not in only_names) or (self.watch_deploy and name not in experience):
                continue
            pouch = _is_effect_pouch(name)
            special = card.get("special_card") or {}
            ordinary_effect = special.get("kind") == "effect" and not special.get("player_id")
            if (not _is_effect_card(card) or card.get("target_stale")
                    or (special and not ordinary_effect)
                    or card.get("ali_maple_verified") or name=="枫叶舞" or ali.name(name) in ali.COINS
                    or action_regions.card_bounds(card) is None
                    or (not pouch and not card.get("catalog_exact") and name not in DIRECT_USE_EFFECT_NAMES)
                    or self._blocked(name) or name in self._ali_effect_pending
                    or self._ali_effect_failed_round.get(name) == self.rounds):
                continue
            rule = effect_rule(name)
            if not rule:
                continue  # no known use/target contract
            if "遗志" in name:
                continue  # requires a confirmed removal from the board before reuse
            if name=="逍遥自在" and len(self.board.heroes)<EFFECT_MIN_HERO_COUNT:
                continue
            target_hero, target = None, None
            if effect_needs_target(name):
                target_hero, target = self.effect_target(rule or {},frame)
                if target is None:
                    continue
            picks = max(1,effect_picks(name))
            try:
                # Reuse the normal selection resolver (not the Maple third-column rule).
                if pouch or effect_picks(name)>0 or (rule or {}).get("性质")=="二次选择":
                    self.use_effect_card(frame,name,target=target,picks=picks,source_card=card)
                elif not self.use_bench_card(frame,card,name,target):
                    continue
                elif (self.execute and target is not None
                      and getattr(frame,"capture_stamp",None) is not None):
                    before = self._ali_effect_count(cards, name)
                    if before:
                        self._ali_effect_pending[name] = (self.rounds, frame.capture_stamp, before)
            except (RuntimeError, ValueError, OSError) as exc:
                self._block(name,4.0)
                self.talk(f"阿离：效果牌 {name} 未发出：{exc}")
                return bool(getattr(frame.view,"_wxq_consumed_frame",False))
            self._block(name,3.0)
            self.talk(f"阿离：使用效果牌 {name}"+(f" → {target_hero}" if target_hero else ""))
            return True
        return False

    def _ali_purchase_pair(self, frame, first, available, energy, cards, priority):
        if not self.execute or self.pending_buys or getattr(frame.view,"_wxq_consumed_frame",False):
            return self.buy(frame,first["slot"],first["name"],first["price"],energy)
        first_box = action_regions.card_bounds(first)
        first_name = ali.name(first["name"])
        def eligible_second(row):
            box = action_regions.card_bounds(row)
            name = ali.name(row["name"])
            if row["slot"] == first["slot"] or box is None or first_box is None:
                return False
            if min(first_box[2],box[2]) > max(first_box[0],box[0]) and min(first_box[3],box[3]) > max(first_box[1],box[1]):
                return False
            if self._blocked(f"购买{row['name']}"):
                return False
            if name == first_name:
                cap = self._ali_shop_cap(name)
                used = max(self._ali_shop_claims.get(name,0),
                           len(self._ali_stage_purchases(self.level).get(name, ())))
                if name == ali.COINER:
                    used = max(used,len(self._ali_counted_purchases))
                return cap is None or used + 2 <= cap
            return True
        second = self._ali_pick_shop([r for r in available if eligible_second(r)],
                                     energy-first["price"],cards=cards,priority=priority)
        if second is None:
            return self.buy(frame,first["slot"],first["name"],first["price"],energy)

        plan = [(r["name"],action_regions.card_bounds(r)) for r in (first,second)]
        sent = 0
        try:
            with frame_guard.shop_pair(frame.view,plan) as token:
                frame._ali_buy_pair_token = token
                balance = energy
                for row in (first,second):
                    if not self._ali_shop_allowed(row["name"],cards) or not self.buy(
                            frame,row["slot"],row["name"],row["price"],balance):
                        break
                    balance -= row["price"]
                    sent += 1
        except frame_guard.ActionCancelled as exc:
            self.talk(str(exc))
        finally:
            if hasattr(frame,"_ali_buy_pair_token"):
                del frame._ali_buy_pair_token
        if sent == 2:
            self.talk(f"阿离同帧连买：{first['name']}（{first['slot']}号）＋{second['name']}（{second['slot']}号）")
        return bool(sent)

    def _ali_reward_from_board(self, frame, observed, cards):
        """Optional reward priority; incomplete recognition never owns this frame."""
        from collections import Counter
        task = getattr(self,"_ali_after_battle",None)
        if task is None or task.stage not in {"detect","deploy"}:
            return None
        if task.combat_pending:
            # Purchases not proven in combat cannot be distinguished from an award.
            task.stage = "end"
            return None
        if self.rounds != task.battle_round+1:
            if self.rounds > task.battle_round+1:
                task.stage = "end"
            return None
        if task.stage == "detect":
            counts = (Counter(n for card in cards if (n := self._ali_seen_hero(card)))
                      if observed.bench_readable and self._ali_ready_bench_clear(frame,cards) else None)
            if task.baseline is not None:
                canonical = Counter()
                for name,count in task.baseline.items():
                    canonical[ali.name(name)] += count
                task.baseline = canonical
            task.identify(counts,getattr(frame,"capture_stamp",0.))
        return task.candidate if task.stage == "deploy" else None

    def _ali_combat_shop(self, frame):
        """Only shop actions in a freshly verified combat frame; never prep actions."""
        from collections import Counter
        vote = getattr(frame,"visual_vote",{}) or {}
        observed = getattr(frame,"board_data",None)
        if (frame.state != STATE_BATTLE or frame.screen is not None
                or not vote.get("combat_shop_verified") or not vote.get("ali_hud_verified")
                or observed is None or observed.phase != STATE_BATTLE
                or type(observed.shop_open) is not bool or getattr(frame,"round",None) is None
                or observed.round_number != frame.round
                or getattr(frame.view,"_wxq_consumed_frame",False)):
            return False
        if (frame.capture_stamp < max(wa.capture_deadline(),wa.last_input_stamp())
                or wa.monotonic_shared()-frame.capture_stamp > ALI_DIRECT_MAX_AGE):
            return False
        self.rounds = frame.round
        self._shop_ready_round = None
        frame._ali_direct_shop = True
        if not self.fixed_level and observed.level is not None:
            self.level = observed.level
        cards = list(observed.bench_cards)
        shop = list(observed.shop_cards) if observed.shop_open else []
        frame.shop_cards = shop if observed.shop_open else None
        shop_ready = self.shop_settled(frame) if observed.shop_open else False
        task = getattr(self,"_ali_after_battle",None)
        pending_before = list(self.pending_buys)
        if pending_before:
            self.settle_pending_buy(cards, shop if shop_ready else None, frame)
            if task is not None and task.battle_round == frame.round and task.combat_pending:
                counts = (Counter(n for c in cards if (n:=self._ali_seen_hero(c)))
                          if observed.bench_readable and self._ali_ready_bench_clear(frame,cards) else None)
                if task.baseline is not None:
                    canonical = Counter()
                    for n,c in task.baseline.items():
                        canonical[ali.name(n)] += c
                    task.baseline = canonical
                for receipt in pending_before:
                    if receipt in self.pending_buys or not receipt.get("combat_purchase"):
                        continue
                    name = ali.name(receipt.get("name"))
                    # Add only the exact proved copy, never the entire current hand
                    # (a late battle frame might already contain the reward).
                    if (receipt.get("_ali_confirmed") and task.baseline is not None
                            and counts is not None and counts[name] > task.baseline[name]):
                        task.baseline[name] += 1
                    else:
                        task.stage = "end"
                    task.combat_pending = max(0,task.combat_pending-1)
        if self._ali_wait_shop_open(frame,observed.shop_open):
            return True
        energy = self._limit_purchase_energy(observed.energy)
        if type(energy) is not int or self.pending_buys:
            return False
        if not observed.bench_readable or len(getattr(frame,"_board_bench_cards",cards)) >= 12:
            return False
        if not observed.shop_open:
            return self.expand_shop(frame)
        if not shop_ready:
            return False
        tier = self.level
        stage_hunt = tier in ali.SHOP_LEVEL_GOALS
        goal_met = stage_hunt and self._ali_book_goal_met(tier)
        hunt = (() if goal_met else tuple(n for n in ali.SHOP_LEVEL_GOALS[tier]
                                         if self._ali_shop_allowed(n,cards))) if stage_hunt else None
        prices = getattr(frame,"_ali_seen_shop_prices",{})
        offers = [dict(row,price=prices.get(row.get("slot"))) for row in shop
                  if row.get("kind")=="英雄" and row.get("name")
                  and row["name"]==row.get("match_name")
                  and float(row.get("score") or 0)>=ali.SHOP_ACCEPT_SCORE
                  and action_regions.card_bounds(row) is not None]
        offer = self._ali_pick_shop(offers,energy,cards=cards,priority=hunt)
        if offer is not None:
            frame._buy_bench_cards = cards
            # With one free bench slot allow just one purchase; a full bench
            # cannot be cleared until the next preparation phase.
            if len(getattr(frame,"_board_bench_cards",cards)) >= 11:
                sent = self.buy(frame,offer["slot"],offer["name"],offer["price"],energy)
            else:
                sent = self._ali_purchase_pair(frame,offer,offers,energy,cards,hunt)
            for receipt in self.pending_buys:
                if receipt not in pending_before:
                    receipt["combat_purchase"] = True
                    if task is not None and task.battle_round == frame.round:
                        task.combat_pending += 1
            return sent
        if (tier >= 6 or goal_met or self._ali_upgrade_sent is not None
                or observed.shop_locked is not False or self._blocked("刷新验帧退避")
                or (tier==2 and energy<4) or (tier==1 and self._ali_book_goal_met(1))):
            return False
        wanted = {ali.name(n) for n in (must_heroes() if hunt is None else hunt)
                  if self._ali_shop_allowed(n,cards)}
        shown = {ali.name(r["name"]) for r in offers}
        if not wanted or (wanted | {ali.CARRY}) & shown:
            return False  # keep known mandatory cards, including unaffordable ones
        ref = frame_refresh_template(frame)
        kind,count = (ref.kind,ref.count) if ref is not None else (None,None)
        free = kind in {"free","temporary"} and type(count) is int and count>0
        paid = kind=="paid" and type(count) is int and count>0 and energy-count>=3
        if not (free or paid):
            return False
        frame._ali_refresh_eligible = True
        self.begin_refresh(frame)
        if self.click(frame,wa.refresh_center(self.config),"刷新商店",verify=False):
            if paid and self.execute:
                self._ali_refresh_balance = (self.rounds,energy-count)
            self.talk("阿离：战斗中刷新找必选英雄")
            return True
        self.refresh_pending = False
        self.refresh_before = self.refresh_prev = None
        return False

    def _ali_prep(self, frame, observed, cards):
        decision_started = time.perf_counter()
        use_battlefield = getattr(self,"ali_battlefield_reader",None) is not None
        if use_battlefield:
            frame._ali_direct_shop = True
        if not getattr(self, "_ali_heluo_banned", False) and ali_observation.heluo_banned(frame.view):
            self._ali_heluo_banned = True
            self.talk("阿离：本局禁河洛，停止为李元芳和武则天刷新")
        confirm = self._ali_confirmation(getattr(observed,"level",None))
        self._settle_ali_deploy(frame,cards if observed.bench_readable else None)
        if not observed.bench_readable and not use_battlefield:
            return False
        shop = list(observed.shop_cards) if observed.shop_open else []
        frame.shop_cards = shop if observed.shop_open else None
        shop_ready=self.shop_settled(frame)
        if self.pending_buys and self.settle_pending_buy(cards,shop if observed.shop_open and shop_ready else None,frame):
            return True
        outstanding={ali.name(p.get("name")) for p in self.pending_buys}
        if self._ali_core_buy is not None:
            outstanding.add(ali.name(self._ali_core_buy[0]))
        reward=getattr(self,"_ali_after_battle",None)
        if reward is not None and reward.stage=="buy_wait":
            outstanding.add(ali.name(reward.buy_name))
        active_shop=observed.shop_open and shop_ready
        # Reserve energy for any clicks whose effect has not been observed.
        energy=self._limit_purchase_energy(observed.energy)
        if type(energy) is int and self.pending_buys:
            energy=min([energy]+[max(0,p["energy"]-p["price"]) for p in self.pending_buys
                                    if type(p.get("energy")) is int and type(p.get("price")) is int])
        if not self.rounds:
            return False
        offers=[]
        if observed.shop_open:
            for item in shop:
                raw=item.get("name")
                slot=item.get("slot")
                # A newly identified card can be bought before the rest of the
                # row finishes animating. Never reuse a pre-refresh slot.
                changed_slot = (use_battlefield and self.refresh_pending and
                                self._refresh_previous_names.get(slot) not in (None,raw))
                if ((active_shop or changed_slot) and raw and raw==item.get("match_name")
                        and float(item.get("score") or 0)>=ali.SHOP_ACCEPT_SCORE
                        and action_regions.card_bounds(item) is not None):
                    prices=getattr(frame,"_ali_seen_shop_prices",None)
                    offers.append(dict(item,price=prices.get(slot) if prices is not None
                                       else self.shop_price(frame,item)))
        # 一级元芳四张目标以购买记录为准。只要本帧费用可支付，升级必须
        # 先于上阵、合成、装备、刷新；不足时用无目标经验牌补经验。
        if not self.fixed_level and observed.level is not None:
            if observed.level != self.level:
                self.level = observed.level
                if self.level >= 4:
                    self.pending_upgrade = None
        early_upgrade_checked = (use_battlefield and self.level == 1
                                 and self._ali_book_goal_met(1) and not self.pending_buys)
        if early_upgrade_checked:
            advanced = self._ali_four_card_progression(frame,observed,cards,upgrade_only=True)
            if advanced or getattr(frame.view,"_wxq_consumed_frame",False):
                return bool(advanced)
            if (self._ali_upgrade_sent is None and observed.bench_readable
                    and self._ali_try_bench_effect(frame,cards,only_names={"研读会","经典研读会"})):
                return True
        if (getattr(frame,"state",None)==STATE_PREP
                and self._ali_use_targetless_special(frame,cards,direct=use_battlefield)):
            return True
        fusion_pending=use_battlefield and self._ali_follow_confirmed_fusion(frame,cards)
        tier = self.level

        board = self._ali_board()
        bench = {}
        hand = {}
        for card in cards:
            raw = _name(card)
            hero = self._ali_seen_hero(card)
            if hero and observed.bench_readable:
                bench.setdefault(hero, card)
            elif observed.bench_readable and action_regions.card_bounds(card) is not None:
                if card.get("ali_maple_verified") and raw == "枫叶舞":
                    hand.setdefault(raw, card)
                elif card.get("catalog_exact") and _category(card) in ("装备", "效果牌"):
                    canonical = (card.get("match") or {}).get("item", {}).get("name") or raw
                    hand.setdefault(ali.name(canonical), card)
        state = dict(round=self.rounds, phase="prep", tier=tier, board=board,
                     free_slots=None, allow_trial_deploy=not self.watch_deploy,
                     bench=[n for n in bench if not self._deploy_position_skipped(n)],
                     allow_bench_fill=(self.rounds > 1 or getattr(frame, "_ali_opening_finished", False)
                                       or any(n in bench for n in (ali.OPENER, ali.COINER))),
                     hand=[n for n in hand if n not in ali.COINS], shop_open=active_shop, energy=energy)
        count_known = self._ali_count_known
        state["yuanfang_purchased"] = len(self._ali_counted_purchases) if count_known else 4
        if use_battlefield and self._ali_yuanfang_closed(cards):
            state["yuanfang_purchased"] = 4
        state["yuanfang_count_unknown"] = not count_known
        state["heluo_banned"] = getattr(self, "_ali_heluo_banned", False)
        state["opener_bought"] = self._ali_opener_bought
        request = confirm.get("action") if tier == observed.level else None
        if (request=="level_up" and confirm.get("carry_unique_max_equipment") is True
                and confirm.get("umbrella")=="bound_carry"
                and ali.name(confirm.get("yuanfang_target"))==ali.ENGINE):
            state.update(umbrella="bound_carry",yuanfang_target=ali.ENGINE,
                         stable=confirm.get("stable") is True,
                         can_fill_next_slot=confirm.get("can_fill_next_slot") is True)
        if request == "bind_umbrella" and confirm.get("umbrella") == "unbound":
            state["umbrella"] = "unbound"
        slots = [None] * len(self.shop_slots())
        for item in shop:
            slot, raw = item.get("slot"), item.get("name")
            if (not raw or raw != item.get("match_name") or not isinstance(slot, int)
                    or not 1 <= slot <= len(slots) or float(item.get("score") or 0) < ali.SHOP_ACCEPT_SCORE
                    or action_regions.card_bounds(item) is None):
                continue
            matched = next((r for r in offers if r["slot"]==slot),None)
            if matched is not None:
                slots[slot - 1] = {"name":raw,"cost":matched["price"]}
        state["shop"] = slots
        if observed.shop_open and observed.energy is not None:
            if ((tier == 1 and not use_battlefield)
                    or (tier in (2, 3) and state.get("stable"))):
                available, cost = wa.read_upgrade_pill(
                    frame.view, wa.player_region(self.config, "upgrade", frame.view))
                state["can_level"] = (available and str(cost).isdigit()
                                      and state["energy"] >= int(cost) and not self.fixed_level)
                if use_battlefield and tier == 1:
                    state["can_level"] = False  # use the dedicated actual-use progression only
            # 免费按钮有独立读数，不要求每张商店牌都识别成功。
            if observed.shop_locked is not True:
                if use_battlefield:
                    ref = frame_refresh_template(frame)
                    free = (ref.count if ref and ref.kind in {"free","temporary"}
                            else 0 if ref and ref.kind == "paid" else None)
                else:
                    free = frame_free_refresh(frame,self.config)
                if free is not None:
                    state["free_refresh"] = free > 0
                if (request == "refresh" and free == 0 and observed.shop_locked is False
                        and shop and len(shop) == len(slots) and art.shop_reading_reliable(shop)
                        and all(slot is not None for slot in slots)
                        and all(ali.known_int(slot["cost"]) for slot in slots)
                        and not any(ali.name(slot["name"]) in ali.CORE for slot in slots)):
                    for field in ("refresh_price", "refresh_energy_reserve", "refresh_target_cost"):
                        state[field] = confirm.get(field)

        if use_battlefield and tier == 2 and len(self._ali_yuanfang_used) >= 4:
            state.update(free_refresh=False, refresh_price=None)

        board_by_name = {ali.name(r["name"]):r for r in board}
        if (use_battlefield and self.execute and ali.COINER in bench and ali.COINER not in board_by_name
                and not self.watch_deploy and isinstance(frame.view,Image.Image)):
            field = self._ali_yuanfang_field_target(frame)
            if field is not None:
                cell, _ = field
                quality,faction = self.hero_info(ali.COINER)
                self.board.deploy(ali.COINER,cell,1,quality,faction)
                board = self._ali_board()
                board_by_name = {ali.name(r["name"]):r for r in board}
                state["board"] = board
                self.talk(f"阿离：李元芳已经在第{cell[0]}排第{cell[1]}列，备战席同名牌走合成")
        sale_pending = self._ali_field_sale
        self._ali_settle_field_sale(frame, observed.energy)
        if sale_pending is not None and self._ali_field_sale is None:
            board = self._ali_board()
            board_by_name = {ali.name(r["name"]):r for r in board}
            state["board"] = board
        if self._ali_field_sale is not None:
            return True  # wait for the next normal heartbeat frame; no new capture
        if self.execute and getattr(frame,"state",None)==STATE_PREP:
            if ali.CARRY in bench or (ali.CARRY in board_by_name and not self.watch_deploy):
                self._ali_carry_swap = True
            opener = self.board.heroes.get(ali.OPENER)
            if (self._ali_carry_swap and opener and not self.watch_deploy
                    and self._ali_field_sale is None and not self._blocked(f"阿离出售{ali.OPENER}")
                    and (ali.CARRY in bench or ali.CARRY in board_by_name)):
                if self._ali_sell_tracked_hero(frame, opener, observed.energy):
                    return True
        if (self.execute and self._ali_carry_swap and ali.CARRY in bench
                and ali.CARRY not in board_by_name and ali.OPENER not in self.board.heroes
                and getattr(frame,"state",None)==STATE_PREP and not self.watch_deploy):
            protected={ali.name(n) for n in must_heroes()} | set(ali.FINAL) | {ali.OPENER}
            for hero in list(self.board.heroes.values()):
                if ali.name(hero.name) in protected or hero.name in self._ali_swap_cleanup_attempted:
                    continue
                if self._ali_sell_tracked_hero(frame,hero,observed.energy):
                    self._ali_swap_cleanup_attempted.add(hero.name)
                    return True
        if self._ali_carry_swap:
            # Never redeploy the transitional hero, including via the generic fallback.
            bench.pop(ali.OPENER,None)
            if ali.OPENER in self.board.heroes:
                bench.pop(ali.CARRY,None)
            state["bench"] = [n for n in state["bench"] if n in bench]
        carry = self.board.heroes.get(ali.CARRY)
        if (self._ali_carry_swap and carry and ali.OPENER not in self.board.heroes
                and not self.watch_deploy and "枫叶舞" in hand and self._ali_maple_allowed(carry.name)):
            center=wa.cell_center(self.config,*carry.cell)
            point=self._ali_bounded_hero_drop(frame,carry.name,center)
            if point is not None and self._ali_give_maple(frame,hand["枫叶舞"],carry.name,point):
                return True
        protected={ali.name(n) for n in must_heroes()} | set(ali.FINAL) | {ali.OPENER}
        full=False
        swap_target=None
        swap_slot=None
        if self._ali_bench_swap is not None:
            old_round,sold,waiting_name,freed_cell=self._ali_bench_swap
            if old_round!=self.rounds or sold in self.board.heroes or waiting_name not in bench:
                self._ali_bench_swap=None
            else:
                swap_target,swap_slot=waiting_name,freed_cell
        if (self.execute and getattr(frame,"state",None)==STATE_PREP and observed.bench_readable
                and not self.watch_deploy and any(n not in board_by_name for n in bench)):
            full=self._ali_field_at_capacity(tier)
            waiting=[n for n in bench if n in protected and n not in board_by_name
                     and not self._deploy_position_skipped(n) and not self._blocked(f"上阵{n}")]
            if full and waiting and not self.pending_buys:
                disposable=[h for h in self.board.heroes.values()
                            if ali.name(h.name) not in protected
                            and not self._blocked(f"阿离出售{h.name}")]
                for hero in sorted(disposable,key=lambda h:(bool(h.equipment),h.awaken,h.level,h.name)):
                    if self._ali_sell_tracked_hero(frame,hero,observed.energy):
                        baseline=ali_observation.BASE_FIELD_CAPACITY.get(tier)
                        self.talk(f"阿离：场上已达{tier}级的{baseline}人上限，出售{hero.name}给必选英雄腾位")
                        return True
            if full and not waiting and not self.pending_buys and self._ali_bench_swap_round!=self.rounds:
                bench_extras=[n for n in bench if n not in protected and not self._deploy_position_skipped(n)
                              and not self._blocked(f"上阵{n}")]
                board_extras=[h for h in self.board.heroes.values()
                              if ali.name(h.name) not in protected and not self._blocked(f"阿离出售{h.name}")]
                # If the waiting hero already stands elsewhere, only its own
                # sale can make that exact bench copy an actual replacement.
                for h in sorted(board_extras,key=lambda h:(bool(h.equipment),h.awaken,h.level,h.name)):
                    desired=next((n for n in bench_extras if n not in board_by_name or n==ali.name(h.name)),None)
                    if desired is None:
                        continue
                    freed_cell=h.cell
                    if self._ali_sell_tracked_hero(frame,h,observed.energy):
                        self._ali_bench_swap=(self.rounds,h.name,desired,freed_cell)
                        self._ali_bench_swap_round=self.rounds
                        self.talk(f"阿离：先出售场上{h.name}，确认后上场备战席{desired}")
                        return True
            if full:
                # No new hero can enter; a same-name fusion still costs no slot.
                bench={n:c for n,c in bench.items() if n in board_by_name}
                state["bench"]=[n for n in state["bench"] if n in bench]
        reward_name = self._ali_reward_from_board(frame,observed,cards) if use_battlefield else None
        if observed.bench_readable and not self.watch_deploy:
            def bench_priority(name):
                order = tuple(dict.fromkeys(((ali.CARRY,) if self._ali_carry_swap else ()) +
                                            (reward_name,ali.OPENER,ali.COINER,ali.CARRY,ali.ENGINE,ali.TANK,*ali.SUPPORT)))
                return (name not in protected,name!=swap_target,order.index(name) if name in order else len(order))
            for hero in sorted(bench,key=bench_priority):
                if (hero in board_by_name or self._deploy_position_skipped(hero)
                        or self._blocked(f"上阵{hero}")):
                    continue
                source = bench[hero]
                actual = _hero_name(source) or _name(source)
                preferred = (self._ali_carry_neighbor(frame) if hero==ali.CARRY else None)
                if hero==swap_target and swap_slot not in self.board.occupied():
                    preferred=swap_slot
                preferred = preferred or deploy_cells().get(actual) or deploy_cells().get(hero)
                # Preserve the configured opening/formation positions.
                if preferred is None:
                    advice = ali.deploy_advice(state,board_by_name,hero,"middle","备战席优先上阵",
                                               lambda action,reason,**fields: fields)
                    cell = advice.get("cell") or advice.get("preferred_cell")
                    if cell:
                        preferred = (cell["row"],cell["column"])
                sent = self.deploy_hero(frame,source,actual,preferred,
                                        bench_snapshot=tuple(_name(c) for c in cards))
                if sent and hero == reward_name:
                    reward.stage = "end"
                if sent and hero==swap_target:
                    self._ali_bench_swap=None
                if sent or getattr(frame.view,"_wxq_consumed_frame",False):
                    return bool(sent)

        if self._ali_use_coin_on_empress(frame,cards,observed.bench_readable):
            return True
        if self._ali_carry_formation_step(frame):
            return True

        # 桑启只接开局枫叶舞；普通装备一律留给公孙离。
        opener = self.board.heroes.get(ali.OPENER)
        if (opener and not self._ali_carry_swap and "枫叶舞" in hand
                and self._ali_maple_allowed(opener.name)):
            center = wa.cell_center(self.config, *opener.cell)
            target = (self._ali_bounded_hero_drop(frame,opener.name,center) if self.execute
                      else self._equip_point_for_hero(frame,opener.name,center))
            if target is not None:
                return self._ali_give_maple(frame,hand["枫叶舞"],opener.name,target)

        # 同名合成不新增站位；只等待该手牌被消耗。
        for hero in self.board.heroes.values():
            name = ali.name(hero.name)
            if name not in ali.CORE or name not in bench or hero.awaken == 4 or (name==ali.COINER and fusion_pending):
                continue
            retry = f"阿离合成{hero.name}"
            if self._blocked(retry) or self._deploy_capped(hero.name):
                continue
            center = wa.cell_center(self.config, *hero.cell)
            target = (self._ali_bounded_hero_drop(frame,hero.name,center) if self.execute
                      else self._equip_point_for_hero(frame,hero.name,center))
            if target is not None:
                self._block(retry, 3.0)
                self._note_deploy_try(hero.name)
                sent = self.use_bench_card(frame, bench[name], hero.name, target)
                if sent and use_battlefield and self.execute and name == ali.COINER:
                    self._ali_fusion_pending = (self.rounds,frame.capture_stamp,
                                               self._exact_bench_count(cards,ali.COINER),time.monotonic())
                return sent
        equipment = self._ali_equip_from_bench(frame, hand) if observed.bench_readable else None
        if equipment is not None:
            gear, source, hero, point = equipment
            return self.equip_card(frame, gear, hero, source, point)

        if observed.bench_readable and self._ali_try_bench_effect(frame,cards):
            return True

        # Book goals use confirmed purchases, never drags or merge counts.
        if (use_battlefield and not early_upgrade_checked and not self.pending_buys
                and (self._ali_upgrade_due(self.level) or self._ali_upgrade_sent is not None)):
            advanced = self._ali_four_card_progression(frame,observed,cards,upgrade_only=True)
            if advanced or getattr(frame.view,"_wxq_consumed_frame",False):
                return bool(advanced)
            tier = self.level

        if use_battlefield:
            raw_bench = getattr(frame,"_board_bench_cards",cards) or []
            bench_busy = bool(self.watch_deploy or self._ali_field_sale
                             or getattr(self,"_effect_followup",None))
            # Fusion/coin/special receipts only suppress duplicate operations on
            # the same card. Other legal shop actions need not wait for them.
            crowded = observed.bench_readable and len(raw_bench) >= 12
            if bench_busy or crowded:
                # Do not spend energy filling an already congested bench or
                # changing its geometry during a pending drag. Next frame
                # again runs the bench organiser above.
                reason = "备战席动作待下一帧" if bench_busy else f"备战席{len(raw_bench)}张，优先整理"
                if reason != getattr(self,"_ali_bench_priority_reason",None):
                    self.talk(f"阿离：{reason}，暂停购买和刷新")
                self._ali_bench_priority_reason = reason
                return False
            self._ali_bench_priority_reason = None

        stage_hunt = use_battlefield and tier in ali.SHOP_LEVEL_GOALS
        hunt = None
        if stage_hunt:
            # 任一目标满四张后，停止追另一个，给升级留能量。公孙离仍全局必选。
            hunt = () if self._ali_book_goal_met(tier) else tuple(
                hero for hero in ali.SHOP_LEVEL_GOALS[tier] if self._ali_shop_allowed(hero,cards)
            )
        if offers:
            available=[r for r in offers if ali.name(r["name"]) not in outstanding]
            offer=self._ali_pick_shop(available,energy,cards=cards,priority=hunt)
            if offer is not None:
                if observed.bench_readable:
                    frame._buy_bench_cards=cards
                elif hasattr(frame,"_buy_bench_cards"):
                    del frame._buy_bench_cards
                log_timing(f"耗时[棋盘读数→购买决策]:{time.perf_counter()-decision_started:.3f}秒")
                return self._ali_purchase_pair(frame,offer,available,energy,cards,hunt)
        if (active_shop and getattr(frame,"state",None)==STATE_PREP
                and type(energy) is int and not self.pending_buys):
            # Every offer here already passed this frame's identity/slot checks.
            # Use the same tier eligibility and limit as the actual purchase path.
            eligible=[r for r in offers if ali.name(r["name"]) not in outstanding
                      and type(r.get("price")) is int and r["price"]>0]
            keep=self._ali_pick_shop(eligible,max((r["price"] for r in eligible),default=0),
                                     cards=cards,priority=hunt)
            if keep is not None and keep["price"]>energy:
                if observed.shop_locked is False:
                    frame._board_shop_lock=False  # use snapshot, no second read
                    if self.hold_shop(frame,keep["name"],keep["price"],energy):
                        return True
                # Preserve any confirmed target, even if the lock state is unclear.
            elif self.hold_target is not None:
                if observed.shop_locked is False and self.lock_round != self.rounds:
                    self.hold_target=self.lock_round=None
                elif (observed.shop_locked is True and keep is None
                      and len({r.get("slot") for r in shop if r.get("kind")=="牌背"
                               or (r.get("name") and r["name"]==r.get("match_name")
                                   and float(r.get("score") or 0)>=ali.SHOP_ACCEPT_SCORE)})==len(slots)):
                    if self.unlock_shop(frame):
                        return True
        if not observed.bench_readable:
            return False
        if not observed.shop_open:
            self.talk("阿离：商店折叠，先展开再检查必选英雄")
            return self.expand_shop(frame)

        refresh_reason = "刷新按钮或费用未读清"
        refresh_complete = not use_battlefield  # Legacy mode keeps its prior policy.
        if use_battlefield:
            wanted = {ali.name(n) for n in (must_heroes() if hunt is None else hunt)
                      if self._ali_shop_allowed(n,cards)}
            shown = {ali.name(r["name"]) for r in offers}
            if tier >= 6:
                refresh_reason = "已到六级，停止刷新"
                refresh_complete = True
            elif not active_shop:
                refresh_reason = "商店换牌未稳定"
            elif observed.shop_locked is not False:
                refresh_reason = "商店已锁或锁定状态未识别"
                refresh_complete = observed.shop_locked is True
            elif self.pending_buys or self._blocked("刷新验帧退避"):
                refresh_reason = "商店有待核对动作"
            elif self._ali_upgrade_sent is not None or (stage_hunt and self._ali_book_goal_met(tier)):
                refresh_reason = "购牌目标已达成，等升级"
                upgrade = getattr(observed,"upgrade",None) or {}
                refresh_complete = (self._ali_upgrade_sent is None and upgrade.get("kind") in ("visible","hidden")
                                    and upgrade.get("sufficient_energy") is not True)
            elif not wanted:
                refresh_reason = "没有需搜索的必选英雄"
                refresh_complete = True
            elif stage_hunt and tier == 2 and (type(energy) is not int or energy < 4):
                refresh_reason = "二级搜牌能量不足 4，停止刷新"
                refresh_complete = type(energy) is int and energy < 4
            elif (wanted | {ali.CARRY}) & shown:
                refresh_reason = "当前商店已有必选英雄，保留店牌"
            else:
                ref = frame_refresh_template(frame)
                kind, count = (ref.kind,ref.count) if ref is not None else (None,None)
                free = kind in {"free","temporary"} and type(count) is int and count > 0
                paid = kind == "paid" and type(count) is int and count > 0
                reserve_level = tier == 1 and self._ali_book_goal_met(1)
                if paid and reserve_level:
                    refresh_reason = "李元芳已买够四张，保留能量升级"
                    upgrade = getattr(observed,"upgrade",None) or {}
                    refresh_complete = (upgrade.get("kind") in ("visible","hidden")
                                        and upgrade.get("sufficient_energy") is not True)
                elif paid and (type(energy) is not int or energy - count < 3):
                    refresh_reason = "付费刷新后不足3能量，保留购牌预算"
                    refresh_complete = type(energy) is int and energy - count < 3
                if free or (paid and not reserve_level and type(energy) is int and energy - count >= 3):
                    frame._ali_refresh_eligible = True
                    self.begin_refresh(frame)
                    if self.click(frame,wa.refresh_center(self.config),"刷新商店",verify=False):
                        if paid and self.execute:
                            self._ali_refresh_balance = (self.rounds,energy-count)
                        self.talk(f"阿离：{'付费 '+str(count)+' 能量' if paid else '免能量'}刷新找必选英雄")
                        return True
                    self.refresh_pending = False
                    self.refresh_before = self.refresh_prev = None
                    refresh_reason = "刷新动作未发出"
                    if getattr(frame.view,"_wxq_consumed_frame",False):
                        return False

        # 徽章圆环算法以局部图为尺度。只检查阵容中需要觉醒的英雄。
        for hero in self.board.heroes.values():
            if not isinstance(frame.view,Image.Image):
                break  # a visual badge requires a real frame, never synthetic/test metadata
            if ali.name(hero.name) not in ali.CORE or hero.awaken == 4:
                continue
            probe = f"阿离徽章{hero.name}"
            if self._blocked(probe):
                continue
            self._block(probe, 2.0)
            center = wa.cell_center(self.config, *hero.cell)
            badge = find_level_badge(frame.view, center)
            if badge:
                level, (x, y) = badge
                w, h = frame.view.size
                radius = round(h * (BADGE_UP + BADGE_DOWN) / 2)
                cx, cy = round(x*w), round(y*h)
                crop = frame.view.crop((cx-radius, cy-radius, cx+radius, cy+radius))
                hero.level = level
                hero.awaken = _awaken_from_badge(crop, (.5, .5)) + 1
            break
        diagnostic = (tier, count_known, state["yuanfang_purchased"],
                      state.get("free_refresh"), state.get("can_level"),
                      observed.shop_locked, state["heluo_banned"],
                      tuple(bench), state["free_slots"])
        if diagnostic != getattr(self, "_ali_last_search_diagnostic", None):
            self._ali_last_search_diagnostic = diagnostic
            self.talk(f"阿离查店：等级={tier}，李元芳购买次数="
                      f"{state['yuanfang_purchased'] if count_known else '未知'}，"
                      f"有免费刷新={state.get('free_refresh', '未确认')}，"
                      f"可升级={state.get('can_level', '未确认')}，"
                      f"锁店={observed.shop_locked}，禁河洛={state['heluo_banned']}，"
                      f"备战席可用英雄={'、'.join(bench) or '无'}")
        if stage_hunt:
            eligible_names = {ali.CARRY, *hunt}
            state["shop"] = [row if row and ali.name(row["name"]) in eligible_names else None
                             for row in slots]
        decision = ali.choose(dict(state,allow_trial_deploy=False,
                                   free_refresh=state.get("free_refresh") if not use_battlefield else False,
                                   refresh_price=state.get("refresh_price") if not use_battlefield else None))
        if (decision["action"] == "review_position" and decision.get("card") == ali.TANK
                and decision.get("occupied_by") == [ali.OPENER] and ali.TANK in bench):
            # 桑启仍在场，使用已有的避让和重试逻辑，保留前排。
            return self.deploy_hero(frame, bench[ali.TANK], ali.TANK, deploy_cells()[ali.TANK],
                                    bench_snapshot=tuple(_name(c) for c in cards))
        if decision["action"] == "review_position" and decision.get("card") in bench:
            decision = ali.choose(dict(state,allow_trial_deploy=False))
        action, name = decision["action"], decision.get("card")
        if action != "hold":
            self.talk(f"阿离：{action} {name or ''} {decision['reason']}")
        if action == "deploy" and name in bench and not self._deploy_position_skipped(name):
            cell = decision.get("cell")
            preferred = (cell["row"], cell["column"]) if cell else None
            source = bench[name]
            return self.deploy_hero(frame, source, _hero_name(source) or _name(source), preferred,
                                    bench_snapshot=tuple(_name(c) for c in cards))
        if action == "buy":
            if stage_hunt:
                return False  # only the already-checked tier targets are eligible
            slot = decision["slot"]
            target = slots[slot - 1]
            if not shop_ready or ali.name(target["name"]) in outstanding or not self._ali_shop_allowed(target["name"],cards):
                return False
            if name in bench and name != ali.COINER:
                return False
            return self.buy(frame, slot, target["name"], target["cost"], state["energy"])
        if action == "level_up" and not (use_battlefield and tier in (1,2,3,4,5,6)) and not self._blocked("升级"):
            if tier > 1 and self._ali_confirmation(observed.level) != confirm:
                return False
            self._block("升级", 3.0)
            if tier > 1:
                self.ali_confirm_after = confirm["stamp"]
            return self.key(frame, "upgrade", "升级", decision["reason"])
        if (shop_ready and not self.pending_buys and action in ("refresh_free", "refresh")
                and (not use_battlefield or request == "refresh" and not stage_hunt and tier < 6)
                and not self._blocked("刷新验帧退避")):
            if action == "refresh":
                if self._ali_confirmation(observed.level) != confirm:
                    return False
                self.ali_confirm_after = confirm["stamp"]
            self.begin_refresh(frame)
            if self.click(frame, wa.refresh_center(self.config), "刷新商店", verify=False):
                return True
            self.refresh_pending = False
            self.refresh_before = self.refresh_prev = None
            return False
        single = action == "bind_umbrella"
        if single and (request != "bind_umbrella" or confirm.get("card") != name):
            return False
        if single or (action == "use_effect" and name in ("妙音", "天籁琴音", "破境之证", "神明垂佑")):
            target = None
            if name == "枫叶舞" and not self._ali_maple_allowed(decision.get("target")):
                return False
            if decision.get("target"):
                hero = next(h for h in self.board.heroes.values() if ali.name(h.name) == decision["target"])
                center=wa.cell_center(self.config,*hero.cell)
                target = (self._ali_bounded_hero_drop(frame,hero.name,center)
                          if self.execute and name=="枫叶舞" else self._equip_point_for_hero(frame,hero.name,center))
                if target is None:
                    return False
            if self._blocked(name):
                return False
            self._block(name, 3.0)
            if single:
                if self._ali_confirmation(observed.level) != confirm:
                    return False
                self.ali_confirm_after = confirm["stamp"]
            if name == "枫叶舞":
                return self._ali_give_maple(frame,hand[name],hero.name,target)
            return self.use_bench_card(frame, hand[name], name, target)
        if action == "equip":
            hero=self._ali_carry_equipment_slot()
            if hero is None or len(hero.equipment)>=MAX_EQUIP_SLOTS:
                return False
            point=wa.cell_center(self.config,*hero.cell)
            return self.equip_card(frame,name,hero.name,hand[name],point)
        if action == "hold" and not observed.shop_open:
            self.talk("阿离：商店折叠，先展开再判断是否有牌可买")
            return self.expand_shop(frame)
        if action == "hold":
            equipment = self._ali_equip_from_bench(frame, hand)
            if equipment is not None:
                gear, source, hero, point = equipment
                return self.equip_card(frame, gear, hero, source, point)
            shop_clear = active_shop and self._ali_ready_shop_clear(offers,energy,cards,priority=hunt)
            bench_clear = observed.bench_readable and self._ali_ready_bench_clear(frame, cards)
            skipped = [n for n in bench if self._deploy_position_skipped(n)]
            status = ("已识别牌位无可买目标" if shop_clear else "已识别牌位仍有可买目标或商店未打开",
                      "备战席已读清" if bench_clear else "备战席未读清",
                      f"本回合跳过上阵：{'、'.join(skipped)}" if skipped else "无可执行上阵",
                      "无可佩戴装备",
                      f"未刷新：{refresh_reason}")
            self.talk("阿离停手检查：" + "；".join(status))
            # A transient rejection or animation is not a decision to stop D.
            # No fixed waiting period: dispatch as soon as the next frame
            # proves all remaining actions are genuinely exhausted.
            pending_action = (self.pending_buys or self.refresh_pending or self._shop_toggle_pending
                              or self.watch_deploy or self.pending_sales or self._ali_field_sale
                              or self._ali_upgrade_sent is not None or getattr(self,"_effect_followup",None))
            if use_battlefield and (not refresh_complete or pending_action):
                return False
            if (self.board.heroes and shop_clear and bench_clear
                    and not getattr(frame.view, "_wxq_consumed_frame", False)):
                return self._ready_tail(frame)
        return False

    def _ali_offer(self, frame, auction=False):
        if auction:
            options = wa.read_auction_cards(frame.view, self.config, self.catalogs)
            if self._auction_target is not None:
                self._advance_auction_target(frame, options)
                return
        else:
            raw = wa.read_selection_options(frame.view, wa.talent_band(self.config), self.catalogs)
            options = wa.actionable_talent_options(raw, frame.view, self.config)
        offers = [str(c.get("name") or c.get("text") or "").strip() for c in options]
        state = dict(round=getattr(frame, "round", None) or self.rounds,
                     phase="auction" if auction else "talent", board=self._ali_board(), offers=offers)
        if auction:
            state["must_heroes"] = must_heroes()
            if self.execute:
                # A rejected or already processed listing must not prevent the next mandatory bid.
                canonical = [ali.name(value) for value in offers]
                state["offers"] = [label for label, key, card in zip(offers, canonical, options)
                                   if key and canonical.count(key) == 1
                                   and key not in self.auction_skip
                                   and card.get("slot") not in self.auction_seen_slots
                                   and self._auction_probe_allowed(card)]
        decision = ali.choose(state)
        name = decision.get("card")
        if auction:
            listing = "、".join(filter(None, offers)) or "未识别"
            summary = f"阿离拍卖：候选 {listing}；{decision['reason']} {name or ''}".rstrip()
            if (cap := decision.get("suggested_bid_cap")) is not None:
                summary += f"，参考上限 {cap} 能量"
            if not self._blocked(summary):
                self._block(summary, 12.0)
                self.talk(summary)
            canonical_offers = [ali.name(value) for value in offers]
            if self.execute and cap is not None and canonical_offers.count(name) == 1:
                card = options[canonical_offers.index(name)]
                if (name not in self.auction_skip
                        and card.get("slot") not in self.auction_seen_slots
                        and self._auction_probe_allowed(card)):
                    self._select_auction_target(frame, card, priority=True, limit=cap)
            return
        if not options:
            # Missing candidate names are not proof that a talent was chosen.
            # Actual single-card previews still close in talent_step.
            if not self._blocked("阿离天赋未读"):
                self._block("阿离天赋未读",1.0)
                self.talk("阿离：天赋候选尚不可读，下一帧重试（不退出真实选项）")
            return
        if decision["action"] == "choose_talent":
            index = decision.get("offer_index")
            choice = options[offers.index(name) if index is None else index]
            reason = decision["reason"]
        else:
            choice = options[0]
            reason = "候选位置已确认，选择首个可用天赋"
        name = wa._talent_label(choice)
        self.talk(f"阿离：{reason} {name}")
        sent = act.select_talent(
            frame, (float(choice["centre"]) / frame.view.width, wa.talent_click_y(self.config)),
            "选择天赋", execute=self.execute, owner=self.owner,
            target_bbox=action_regions.card_bounds(choice), detail=name)
        if sent is not False:
            self._record_talent(choice, "伞阿离")
            self._arm_talent_space(frame=frame,box=action_regions.card_bounds(choice))

    def prep_step(self, frame: Frame, allow_deploy: bool = True) -> bool:
        """执行一个备战动作;没有可做的动作时点击准备并返回 True。

        ``allow_deploy=False``（战斗阶段）时仍然买牌、刷新、升级、出售、
        用牌、穿装备，只是不把英雄/卡牌拖到战场上，也不按 G 准备。
        """
        if self.execute and _BENCH_PREHEAT.is_set():
            # 接管一局也不让首次建库卡住主循环；下一帧继续判断前景/阶段，
            # 不用空手牌或残缺结果作买卖、上阵决策。
            return False
        must = must_heroes()
        # 额外上阵的英雄(策略/额外上阵.json,如 1 费弈星):1 级买一只,
        # 每局最多一只,场上/备战席已经有一只就不再买。
        extras = extra_heroes()
        # Frame 截图时已经读过顶栏，同一帧没有读到则不再重复识别。
        rounds = getattr(frame, "round", None)
        if rounds is not None and rounds != self.rounds:
            self._ali_core_search = None
            self.rounds = rounds
            # 上一回合的天赋展示页不会跨回合留着,别拿旧时间戳去点空白。
            self.talent_selected_at = 0.0
            self.expand_wait_until = 0.0
            if lineups.ali_mode:
                self._shop_toggle_pending = self._shop_toggle_confirmed_at = None
            # 备战段计时从回合切换算起(超时收手机制已删除)。
            self.prep_since = time.time()
        if not allow_deploy:
            # 战斗阶段允许按原策略买牌；备战结束状态不跨阶段。
            self._shop_ready_round = None
            if lineups.ali_mode:
                self._shop_toggle_pending = self._shop_toggle_confirmed_at = None
        if self.prep_since <= 0:
            self.prep_since = time.time()
        # 开局左侧"我的/阵容组合"抽屉常是展开的,会挡住备战席和准备按钮,
        # 点战场空白处把它收起来,再按备战流程走。
        battlefield_ready = (lineups.ali_mode and getattr(self,"ali_battlefield_reader",None) is not None
                             and frame.state == STATE_PREP and frame.screen is None
                             and bool(getattr(frame,"visual_vote",{}).get("ali_hud_verified")))
        if not battlefield_ready and lineup_panel_open(frame.view):
            self.talk("左侧阵容面板挡住了备战,按 ESC+空格 关闭")
            self.key(frame, "blank", "关闭阵容面板")
            return True
        if lineups.ali_mode and not allow_deploy:
            return False
        if not lineups.ali_mode and allow_deploy and self._fast_prep_allowed(frame):
            if self._fast_shop_buy(frame, must) or getattr(frame.view, "_wxq_consumed_frame", False):
                return True
            if self._fast_deploy(frame) or getattr(frame.view, "_wxq_consumed_frame", False):
                return True
        reader = getattr(self,"ali_battlefield_reader",None) if lineups.ali_mode else None
        fast_level = getattr(reader,"fast_level",None)
        board_started = time.perf_counter()
        want_upgrade = reader is not None and (self._ali_upgrade_due(self.level)
                         or self._ali_upgrade_sent is not None or bool(self.pending_buys))
        fast_upgrade = getattr(reader,"fast_upgrade",None) if want_upgrade else None
        observed = getattr(frame,"board_data",None)
        if observed is None:
            observed = read_board_frame(frame,self.config,self.shop_slots(),fast_level=fast_level,
                                        fast_upgrade=fast_upgrade,fast_energy=getattr(reader,"fast_energy",None))
        if reader is not None:
            log_timing(f"耗时[策略读取本帧棋盘]:{time.perf_counter()-board_started:.3f}秒")
        if reader is not None:
            if self._ali_wait_shop_open(frame, observed.shop_open):
                return True
            if (frame.state == STATE_PREP and not observed.shop_open
                    and self._shop_ready_round != self.rounds):
                return self.expand_shop(frame)
        else:
            self._release_shop_toggle(frame,observed.shop_open)
            if self._shop_toggle_inflight(frame,observed.shop_open):
                return True
        # 不只在回合切换时校验：错误拖拽即使发生在当前回合，也要在
        # 下一张可识别的备战画面中及时清掉，不能长期污染棋盘摘要。
        self._reconcile_empty_board(frame)
        # 每回合开战前更新一次棋盘状态(英雄等级/位置)。放在收起阵容面板
        # 之后,看得见战场才读得准;每回合只做一次,不会拖慢每个备战动作。
        if reader is None and self.board.updated_round != self.rounds:
            self.refresh_board(frame, rounds if rounds is not None else self.rounds)
        # 等级只接受本帧实读；读不到则保留策略等级，不用回合推算。
        odds_level = observed.level
        if not self.fixed_level and odds_level is not None and odds_level != self.level:
            previous = self.level
            self.level = odds_level
            self.talk(f"棋手等级：{previous} → {odds_level}（本帧识别）")
            if odds_level >= 4:
                self.pending_upgrade = None
        cards = list(observed.bench_cards)
        frame._buy_bench_cards = cards
        if lineups.ali_mode:
            sent = self._ali_prep(frame,observed,cards)
            if (reader is not None and not sent and not getattr(frame.view,"_wxq_consumed_frame",False)
                    and self.board.updated_round != self.rounds):
                self.refresh_board(frame,rounds if rounds is not None else self.rounds)
            return sent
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
            keep: list[tuple[str, float, int | None]] = []
            for watch_name, watched_at, pouch_count in self.watch_used:
                if now_ts - watched_at > 15.0:
                    continue
                if now_ts - watched_at <= 1.5:
                    keep.append((watch_name, watched_at, pouch_count))
                    continue
                if pouch_count is not None:
                    # Another bag of the same type is not proof that the drag failed.
                    if count_effect_pouches(cards) < pouch_count:
                        continue
                elif not any(wa._same_card_name(item, watch_name) for item in names):
                    keep.append((watch_name, watched_at, pouch_count))
                    continue
                self._block(watch_name, 60.0)
                self.talk(f"{watch_name} 上次使用未确认（备战席数量未减少），60 秒内不再用")
            self.watch_used = keep
        if self.watch_deploy:
            self._settle_deploy_watch(frame, frame_population(frame))

        # 0. 天赋选完后的单卡预览:整屏只剩刚选中的那一张卡,点空白处关掉
        #    (那张卡只是展示,不关掉会一直挡住备战操作)。卡名能落回目录
        #    就立刻关;目录里没有的天赋(如"机器头")读不出来,也不能干等:
        #    页面几秒没变化就按"卡在展示页"点空白。点空白只会收起商店/预览,
        #    在备战里没有副作用,所以商店收起时点一下是安全的。
        if self.talent_selected_at > 0:
            preview = talent_preview_name(frame, self.config)
            if preview is not None:
                self.talent_selected_at = 0.0
                self.talk(f"策略:天赋「{preview}」的预览卡还开着,按 ESC+空格 关闭")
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
                    "按 ESC+空格 关闭"
                )
                self.key(frame, "blank", "关闭天赋展示")
                return True

        if allow_deploy and self._fill_open_seat(frame, cards):
            return True
        if getattr(frame.view,"_wxq_consumed_frame",False):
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
                if self._attempt_field_sale(frame, hero, cell, trigger=True):
                    return True
            else:
                self._finish_pending_sale(hero)

        # 0.5 商店展开时,最多只能有一张牌认不出,而且不能有三张以上分数低于
        #     0.5(换牌/开门动画、悬浮蓝光、压暗的帧会整体掉分)。认不出两张
        #     以上时,认不出的可能正是必拿英雄,刷新会把它刷掉、买牌也可能
        #     点错格:这一帧作废,不发任何鼠标事件,立刻重拍。只差一张时照常
        #     分析,那一格不给英雄名、买牌不会点它。
        if observed.shop_open:
            heroes = observed.shop_cards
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
            if (
                self._blocked(f"上阵{hero}")
                or self._deploy_capped(hero)
                or self._deploy_position_skipped(hero)
            ):
                continue
            # 只把首选位传给 deploy_hero；实际候选序号由它统一选择，避免
            # 预选与执行各推进一次，跳过第二候选位。
            cell = (
                fixed.get(hero)
                or legacy.get(hero)
                or (extras.get(hero) or {}).get("cell")
            )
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
                    # Return to the main frame stream. The fast path requires
                    # confirmed population growth before dispatching another drag.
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

        # 瑶的手牌只认实机精确 OCR 的裸名。带后缀的五种卡只在选项框点，
        # 「小鹿的庇护」仍走装备流程，不当作神奇小鹿。
        if self._try_yao_deer(frame,cards):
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
            self.talk(f"策略1:使用备战席的{mirror}")
            try:
                self.use_effect_card(frame, mirror, source_card=card)
            except frame_guard.TargetChanged as exc:
                self.talk(f"未发出:{exc}")
                return True
            except (RuntimeError, ValueError) as exc:
                self._block(mirror)
                self.talk(f"跳过:{exc}")
            self._note_effect_use_try(mirror)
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
                energy = frame_energy(frame, self.config)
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
                    if getattr(frame.view, "_wxq_consumed_frame", False):
                        return True  # failed validation requires a new recognition frame

        # 3. 锦囊牌(效果牌;"复印机"这类目录归在天赋牌里的消耗牌也算;
        #    目录里没有的"N阶效果锦囊"锦囊袋按名字认,见 _is_effect_card)
        effects = [
            card
            for card in cards
            if _is_effect_card(card) and not self._blocked(_effect_use_name(card))
        ]
        effects.sort(key=lambda card: not _is_effect_pouch(_effect_use_name(card)))
        for card in effects:
            name = _effect_use_name(card)
            pouch = _is_effect_pouch(name)
            if pouch and (frame.state != STATE_PREP
                          or action_regions.card_bounds(card) is None
                          or any(count is not None for _, _, count in self.watch_used)):
                continue
            # 2026-11-30 12:20 bug1 修复:每回合每张牌最多试用 2 次。OCR 残影
            # /假成功会让同一张牌被反复重试("简易协作"9 次死循环)。
            if self._effect_use_capped(name):
                continue
            rule = effect_rule(name)
            if rule is None:
                continue  # S2 未收录牌不按旧规则使用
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
                self.use_effect_card(frame, name, target=target, picks=picks, source_card=card)
            except (RuntimeError, ValueError) as exc:
                self._block(name)
                self.talk(f"跳过:{exc}")
            else:
                # 2026-11-30:所有锦囊使用后都监控防"假成功",不只拖到英雄
                # 身上的。实机发现"终极复印机"拖到战场后弹回,被反复重试
                # 14 次(OCR 截断成"终极复",规则表匹配不到就重试)。下一帧
                # 顺路看它有没有真从备战席消失,还在就封 60 秒。
                # 2026-11-30 12:20 bug1:改队列(同名多张牌会同时待核)。
                self.watch_used.append((name, time.time(), count_effect_pouches(cards) if pouch else None))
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
                if self._attempt_field_sale(frame, name, cell):
                    return True
            # 不处理没有上阵记录的场上单位。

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
                    # 已失败/满员时继续跑装备与商店，不能反复吃掉整帧。
                    self._block(f"上阵{hero}", 2.0)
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

        if getattr(frame.view, "_wxq_consumed_frame", False):
            return False

        # 5. 商店:只在真正需要买牌时才展开,而不是每轮都检查。
        # 2026-12-02 用户反馈"依旧频繁展开商店":上场英雄后游戏自动折叠,
        # 但步骤5每次都展开,导致频繁开关。改为只在商店已有牌可买时才展开。
        shopping = self._shop_ready_round != self.rounds
        shop_is_open = shopping and observed.shop_open
        # 折叠帧里看不见商店卡，不把背景强行识别成四张卡。
        # 仍由原有购物阶段与展开保护决定是否打开；打开后再读新帧。
        if shopping and not shop_is_open and self.expand_shop(frame):
            return True

        # 5.1 商店里的必拿英雄;四级以前顺带买一只额外英雄(弈星)。
        # 牌位按主卡图拟合认英雄(wanxiangqi_art):比读牌名快得多,也不会把
        # "例退场:获得1张1阶英雄兑换券"这类说明字当成牌名。
        if shop_is_open:
            if not self.shop_settled(frame):
                if self._buy_verified_target_during_refresh(frame,must):
                    return True
                # 这一帧是点刷新之前(或者刚点完那一瞬间)拍的:牌面还在换,
                # 拿它点"必拿英雄"的格子可能买到刚换进来的别的牌。
                key = f"等商店换牌{self.rounds}"
                if key not in self.hinted:
                    self.hinted.add(key)
                    self.talk("策略4:刚刷新过商店,等新牌摆好再分析商店")
                return True
            # 这一帧展开商店时已经认过一遍(0.5 那段),直接复用。
            heroes = observed.shop_cards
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
                        # 下一帧先核对购买再买下一张，避免嵌套抓图抢占换帧。
                        return True
                    if getattr(frame.view, "_wxq_consumed_frame", False):
                        return True  # do not turn a rejected buy into another click on the same frame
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
            free = frame_free_refresh(frame, self.config) or 0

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
                and not self._blocked("刷新验帧退避")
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
                        if self._yield_after_rejected_refresh(frame):
                            return False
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
                    energy = frame_energy(frame, self.config)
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
                            if self._yield_after_rejected_refresh(frame):
                                return False
                        else:
                            return True

        # 7. 装备牌(按类型挑英雄:物理→阿轲/裴擒虎,法术→猪八戒,
        #    防御→猪八戒/明世隐;目标席位就是该英雄的固定上阵位置)
        #    排在最后:买牌、刷新、上阵都做完、没有别的动作时再穿装备,
        #    免得先穿装备占了备战席动作的顺序(2026-11-16 用户要求)。
        # 装备按牌面缩略图认(名称行 OCR 只用来预筛英雄/效果牌):OCR 读错
        # 装备名时以前整张牌会被跳过,读对了也可能把起点定在名称行上。
        if getattr(frame.view, "_wxq_consumed_frame", False):
            return False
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
                if getattr(self, "_equipment_failed_round", {}).get(_name(candidate), -1) == self.rounds:
                    continue
                hero, point = self.equip_target(candidate)
                if hero is not None and point is not None and not any(
                    key[0] == hero for key in self.watch_deploy
                ) and self._equip_point_for_hero(frame, hero, point) is not None:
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

    def _yield_after_rejected_refresh(self, frame: Frame) -> bool:
        # A guard rejection invalidates the plan's original frame. Do not
        # follow it with a doomed equipment drag or ready click from that frame.
        if not getattr(getattr(frame,"view",None),"_wxq_consumed_frame",False):
            return False
        self._block("刷新验帧退避", 1.6)
        return True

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

        if not allow_deploy:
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
            # 商店展开不遮挡此棋盘，准备按钮已由本帧确认。不主动收店。
            if self.board.updated_round != self.rounds:
                self.refresh_board(frame, getattr(frame, "round", None) or self.rounds)
            if not allow_deploy:
                # 战斗阶段：买牌/刷新等动作都做完了就等战斗结束，绝不按 G。
                return False
            frame.ready_touch_point = centre
            action_regions.publish(frame,action_regions.button_id(label),
                                   getattr(centre,"bbox",None),label=label,point=centre)
            self.talk(f"没有可执行的动作，尝试{label}")
            if not self.key(frame, "ready", label):
                return False
            self._shop_ready_round = self.rounds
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
    def _arm_talent_space(self, *, frame=None, box=None) -> None:
        self.talent_selected_at = time.time()
        self._talent_space_until = self.talent_selected_at + 7.0 if self.execute else 0.0
        self._ali_talent_click_proof = ((frame.view,box)
                                        if self.execute and frame is not None and box else None)

    def _apply_action_recovery(self, frame: Frame) -> bool:
        if not self.execute:
            return False
        eligible = (frame.state in (
            STATE_PREP,STATE_TALENT,STATE_BATTLE,STATE_AUCTION,scene_bridge.SELECTION,
        ) or (getattr(frame,"screen",None) or {}).get("name")=="局内·左侧天赋详情")
        if not eligible:
            return False
        captured_at=getattr(frame,"captured_at",0.)
        if not 0. <= time.time()-captured_at <= 2.0:
            return False
        target=frame_guard.next_recovery(captured_at)
        if target is None:
            return False
        try:
            sent=wa.press_recovery_space(frame,self.owner)
        except (RuntimeError,OSError,ValueError) as exc:
            self.talk(f"恢复空格未确认（{target}）：{exc}")
        else:
            self.talk(f"恢复空格{'已发送' if sent else '未发出'}（{target}）")
        return True

    def _apply_talent_space(self, frame: Frame) -> bool:
        expires=getattr(self,"_talent_space_until",0.)
        if not expires:
            return False
        if time.time()>=expires:
            self._talent_space_until=0.
            return False
        if getattr(frame,"captured_at",0.)<self.talent_selected_at:
            return True
        screen=getattr(frame,"screen",None) or {}
        name=screen.get("name")
        label=getattr(getattr(frame,"rule",None),"label","")
        proof=None
        if name=="局内·左侧天赋详情" and screen.get("context_boxes"):
            proof=screen["context_boxes"][0]
        elif label=="天赋选择后-天赋预览" and frame.state not in (STATE_BATTLE,STATE_LOBBY):
            # Single centered preview's name and art; verified as a card,
            # not a generic empty board region or old pre-click selection.
            proof=(.40,.29,.60,.67)
        elif frame.state==STATE_TALENT and name is None and label=="天赋选择":
            original=getattr(self,"_ali_talent_click_proof",None)
            if original and frame_guard.verify_roi(original[0],frame.view,original[1]):
                proof=original[1]  # same post-click selection still visible
        elif frame.state in (STATE_BATTLE,STATE_AUCTION,STATE_LOBBY) or (
                frame.state==STATE_PREP and (
                    getattr(frame,"visual_vote",{}).get("prep_controls_verified")
                    or getattr(frame,"ready_touch_point",None) is not None)):
            self._talent_space_until=0.
        if proof is None:
            return False
        ready_at=self.talent_selected_at+.50
        if time.time()<ready_at or getattr(frame,"captured_at",0.)<ready_at:
            # Don't close the overlay through another branch before the
            # requested half-second and a truly post-deadline frame.
            return True
        self._talent_space_until=0.  # one attempt, including uncertain dispatch
        try:
            wa.press_talent_space(frame,proof,self.owner)
        except (RuntimeError,OSError,ValueError) as exc:
            self.talk(f"天赋后 Esc+空格未确认：{exc}")
        return True

    def ali_maple_choice_step(self, frame: Frame, *, enabled: bool = False) -> None:
        """One right-column suggestion/selection per confirmed Maple panel."""
        if (not lineups.ali_mode or frame.state != ali_observation.MAPLE_STATE
                or getattr(self, "_ali_maple_latched", False)):
            return
        choices = ali_observation.maple_choices(frame.view)
        if len(choices) != 3:
            return
        self.talk(f"阿离枫舞强化：选择第 3 项「{choices[2]}」")
        if not enabled:
            self._ali_maple_latched = True
            return
        fresh = frame
        if self.execute:
            try:
                fresh = Frame(self.execute, read_state=False)
            except (OSError, RuntimeError, ValueError):
                self.talk("阿离枫舞强化：未取到复核帧，不点击")
                return
            old_stamp = getattr(frame, "capture_stamp", None)
            new_stamp = getattr(fresh, "capture_stamp", None)
            if old_stamp is None or new_stamp is None or new_stamp <= old_stamp:
                self.talk("阿离枫舞强化：不是新帧，不点击")
                return
        fresh_choices = ali_observation.maple_choices(fresh.view)
        if (fresh_choices != choices and not (
                len(fresh_choices)==3 and ali_observation.MAPLE_POSITIONAL_OPTIONS in (choices,fresh_choices))):
            return
        target = ali_observation.maple_click_target(fresh.view, wa.read_visible_texts)
        if target is None:
            self.talk("阿离枫舞强化：右侧牌名未复核，不点击")
            return
        point, bounds = target
        if self.click(fresh, point, f"阿离枫舞强化 {fresh_choices[2]}", target_bbox=bounds):
            self._ali_maple_latched = True
            self.talk("阿离枫舞强化：已提交右侧选择；尚未核实获得")

    def xiangxiang_choice_step(self, frame: Frame) -> bool:
        options = wa.read_xiangxiang_overlay(frame.view)
        if not options:
            self._last_xiangxiang_row = None
            return False
        row = tuple(option["text"] for option in options)
        if row != getattr(self, "_last_xiangxiang_row", None):
            first = options[0]
            name = first["text"]
            if self.click(frame, first["point"], f"香香强化·第1项 {name}",
                          target_bbox=first["bbox"]):
                self._last_xiangxiang_row = row
        return True

    def talent_step(self, frame: Frame) -> None:
        now = time.time()
        rule_label = str(getattr(getattr(frame, "rule", None), "label", "") or "")
        if rule_label == state_rules.TALENT_BACK_WAIT:
            self.talent_screen_since = 0.0
            if not self._blocked("天赋牌背等待"):
                self._block("天赋牌背等待", 1.0)
                self.talk("天赋牌背尚未翻面：等待下一帧，不进行 ESC 或商店操作")
            return
        # 2026-12-06 模板已能单独认出“天赋选择后-天赋预览”：这一屏只有
        # 一张卡，不能再走 talent_action（只会读到 1 个候选然后报错）。
        if rule_label == "天赋选择后-天赋预览":
            self.talent_selected_at = 0.0
            self.talent_screen_since = 0.0
            self.talk("策略:天赋预览页,按 ESC+空格 关闭")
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
            not lineups.ali_mode and now - self.talent_screen_since >= TALENT_STUCK_SECONDS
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
            self.talk("策略:天赋选择画面长时间没变化,可能是天赋展示页,按 ESC+空格 关闭")
            self.key(frame, "blank", "关闭天赋展示")
            return
        if lineups.ali_mode:
            return self._ali_offer(frame)
        self.talk("策略:按天赋牌排序选择天赋")
        try:
            observed_round=getattr(frame,"round",None)
            if isinstance(observed_round,int) and observed_round>self.rounds:
                self.rounds=observed_round
            choice = act.talent_choice(
                self.config,
                frame.path,
                frame.box,
                frame.rect,
                self.execute,
                self.owner,
                source_view=frame.view,
            )
            self._record_talent(choice, "按优先度")
            # 点击已经消耗识别帧，下一帧确认预览仍在后再关闭。
            self._arm_talent_space()
            return
        except frame_guard.ActionCancelled:
            raise  # A rejected crop consumes this frame; never pick a fallback on it.
        except RuntimeError as exc:
            options = wa.read_selection_options(
                frame.view, wa.talent_band(self.config), self.catalogs
            )
            if any(special_card_exact(option.get("text"), "xiangxiang_weapon_choice")
                   for option in options):
                self.talk("识别到香香的武器改造候选，不走天赋兜底")
                return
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
                            "策略:天赋预览面板挡住了画面,按 ESC+空格 关闭"
                        )
                        self.key(frame, "blank", "关闭天赋预览")
                        return
                    if not wa.actionable_talent_options(options, frame.view, self.config):
                        self.talk("天赋候选缺少可用边界或已停用，下一帧重识别")
                        return
                    self.talk(
                        f"天赋只读到 {len(options)} 张"
                        f"（{choice.get('text') or '?'}，模板={rule_label or '无'}），"
                        "直接选这张"
                    )
                    sent = act.select_talent(
                        frame,
                        (
                            float(choice["centre"]) / frame.view.width,
                            wa.talent_click_y(self.config),
                        ),
                        "选择天赋",
                        execute=self.execute,
                        owner=self.owner, target_bbox=action_regions.card_bounds(choice),
                        detail=f"{wa._talent_label(choice)}（只读到一张）",
                    )
                    if self.execute and sent is False:
                        return
                    self._record_talent(choice, "只读到一张")
                    self._arm_talent_space()
                    return
                key = f"天赋候选读空{self.rounds}"
                if key not in self.hinted:
                    self.hinted.add(key)
                    self.talk(
                        f"天赋候选一张都没读到（模板={rule_label or '无'}），"
                        "已存图，下一帧重试"
                    )
                return
            eligible = wa.actionable_talent_options(options, frame.view, self.config)
            if not eligible:
                self.talk("天赋候选缺少可用边界或已停用，下一帧重识别")
                return
            choice = eligible[0]
            self.talk(
                f"天赋读取兜底({exc}),改选最左边的可用候选:"
                f"{choice.get('text') or '?'}"
            )
            sent = act.select_talent(
                frame,
                (
                    float(choice["centre"]) / frame.view.width,
                    wa.talent_click_y(self.config),
                ),
                "选择天赋",
                execute=self.execute,
                owner=self.owner, target_bbox=action_regions.card_bounds(choice),
                detail=f"{wa._talent_label(choice)}（表外兜底）",
            )
            if self.execute and sent is False:
                return
            self._record_talent(choice, "表外兜底")
            self._arm_talent_space()

    def _record_talent(
        self, choice: dict[str, Any] | None, note: str = ""
    ) -> None:
        """把这一轮选的天赋记进本局状态(``日志/棋盘状态.json`` 的"天赋")。"""
        if not self.execute or not choice:
            return
        name = str(choice.get("name") or choice.get("text") or "").strip()
        if not name:
            return
        if any(t.get("名称") == name and t.get("回合") == self.rounds
               for t in self.board.talents):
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

    @staticmethod
    def _auction_label(card):
        return str(card.get("name") or card.get("text") or "")

    def auction_step(self, frame: Frame) -> None:
        if lineups.ali_mode:
            return self._ali_offer(frame, auction=True)
        cards = wa.read_auction_cards(frame.view, self.config, self.catalogs)
        listing = "、".join(self._auction_label(card) or "?" for card in cards)
        if listing != self.auction_listing:
            self.auction_listing = listing
            self.talk(f"拍卖卡牌:{listing or '(空)'}")
        if self._auction_target is not None:
            self._advance_auction_target(frame, cards)
            return
        if getattr(frame, "visual_vote", {}).get("auction_raise_fallback"):
            self._auction_raise(frame, cards, listing)
            return
        must = must_heroes()
        extras = extra_heroes()
        order = {hero: i for i, hero in enumerate(hero_priority_order())}
        for card in sorted(cards, key=lambda item: order.get(self._auction_label(item), len(order))):
            name = str(card.get("name") or "")
            slot = int(card.get("slot") or 0)
            if (card.get("category") != "英雄" or not name or name in self.auction_skip
                    or slot in self.auction_seen_slots or not self._auction_probe_allowed(card)):
                continue
            if name in must or (name in extras and name not in self.extra_owned):
                self._select_auction_target(frame, card, priority=True)
                return
        self._auction_raise(frame, cards, listing)

    def _auction_probe_allowed(self, card) -> bool:
        slot = int(card.get("slot") or 0)
        return (action_regions.card_bounds(card) is not None
                and time.monotonic() >= self.auction_probe_at.get(slot, 0.0))

    def _auction_identity(self, card):
        label = self._auction_label(card)
        return ali.name(label.strip()) if lineups.ali_mode else label

    def _select_auction_target(self, frame, card, *, priority, limit=3):
        name = self._auction_identity(card)
        slot = int(card.get("slot") or 0)
        bounds = action_regions.card_bounds(card)
        if not name or not slot or bounds is None:
            return
        # Only one mouse input per recognized frame. The next main-loop frame
        # must independently show the same card and the new bid control.
        if act.select_auction_card(frame, card["centre"], "选择拍卖卡牌",
                                   execute=self.execute, owner=self.owner,
                                   detail=name, target_bbox=bounds) is False:
            return
        self.auction_probe_at[slot] = time.monotonic() + 3.0
        self._auction_target = SimpleNamespace(
            name=name, slot=slot, cx=card["centre"][0], priority=priority, limit=limit,
            stamp=max(frame.captured_at, time.time()) if self.execute else frame.captured_at,
            last=None, empty=0,
        )

    def _advance_auction_target(self, frame, cards) -> None:
        target = self._auction_target
        if frame.captured_at <= target.stamp:
            return
        target.stamp = frame.captured_at
        still_present = any(
            self._auction_identity(c) == target.name and abs(c["centre"][0] - target.cx) < .024
            and int(c.get("slot") or 0) == target.slot and action_regions.card_bounds(c)
            for c in cards
        )
        price = wa.read_bid_price(frame.view, self.config) if still_present else None
        if price is None:
            target.empty += 1
            if target.empty >= 2:
                if target.last is not None:
                    self.auction_seen_slots.add(target.slot)
                elif target.priority:
                    _, give_up = auction_no_button_action(self.auction_nobutton, target.name)
                    if give_up:
                        self.auction_skip.add(target.name)
                self._auction_target = None
                self.auction_raise_active = None
            return
        target.empty = 0
        self.auction_nobutton.pop(target.name, None)
        if not target.priority:
            if target.last is None and price != 2:
                self._auction_target = None
                return
            if target.last is not None:
                if price >= 4:
                    self.auction_skip.add(target.name)
                    self._auction_target = None
                    self.auction_raise_active = None
                # 3 is leading; <=2 may be a stale button. Never repeat the
                # same bid on an unchanged reading in this branch.
                return
            if self._auction_click_bid(frame, frame.view, target.name) is not False:
                target.last = 2
                self.auction_seen_slots.add(target.slot)
                self.auction_raise_active = target.name
                if self.execute:
                    target.stamp = time.time()
            return
        # Respect the selected card’s price cap and leading detection, and do not
        # place another bid on the same or a backwards price reading.
        if target.last is None:
            target.last = self.auction_bids.get(target.name)
            if target.last is None:
                target.last = wa.load_auction_bid(target.name)
        decision, _ = wa.auction_decision(price, target.last, target.limit)
        if decision == "stop":
            self.auction_seen_slots.add(target.slot)
            self.auction_skip.add(target.name)
            self._auction_target = None
            return
        if decision != "bid":
            return
        x,y,w,h = wa.auction_bid_button(self.config, frame.view)
        sent = act.place_bid(frame, (x+w/2,y+h/2), "出价",
                             target_bbox=frame_guard.from_xywh((x,y,w,h)),
                             execute=self.execute, owner=self.owner,
                             detail=f"{target.name},{price} 能量(上限 {target.limit})")
        if sent is not False:
            target.last = price
            self.auction_bids[target.name] = price
            self.auction_seen_slots.add(target.slot)
            if self.execute:
                target.stamp = time.time()
                wa.save_auction_bid(target.name, price)

    def _auction_click_bid(self, frame: Frame, view: Image.Image, label: str) -> bool:
        x,y,w,h = wa.auction_bid_button(self.config, view)
        sent = act.place_bid(frame, (x+w/2,y+h/2), "出价",
                             target_bbox=frame_guard.from_xywh((x,y,w,h)),
                             execute=self.execute, owner=self.owner,
                             detail=f"{label},2 能量(抬价上限 2)")
        if sent is False:
            return False
        self.auction_bids[label] = 2
        if self.execute:
            wa.save_auction_bid(label, 2)
        return True

    def _auction_raise(self, frame: Frame, cards: list[dict[str, Any]], listing: str) -> None:
        if self._auction_target is not None:
            self._advance_auction_target(frame, cards)
            return
        for card in cards:
            label = self._auction_label(card)
            slot = int(card.get("slot") or 0)
            if (label and slot not in self.auction_seen_slots and label not in self.auction_skip
                    and self._auction_probe_allowed(card)
                    and label not in self.auction_bids and wa.load_auction_bid(label) is None):
                self._select_auction_target(frame, card, priority=False)
                return
        if listing != self.auction_skipped:
            self.auction_skipped = listing
            self.talk("拍卖:当前没有可抬价的候选，等下一帧")


# ---------------------------------------------------------------------------
# 主循环
# ---------------------------------------------------------------------------


def _process_memory_snapshot() -> tuple[float, float, int]:
    """Return this process tree's RSS MiB, physical RAM MiB, and process count."""
    result = subprocess.run(
        ["ps", "-axo", "pid=,ppid=,rss="],
        check=True,
        capture_output=True,
        text=True,
        timeout=5,
    )
    processes: dict[int, tuple[int, int]] = {}
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) != 3:
            continue
        try:
            pid, parent, rss_kib = map(int, fields)
        except ValueError:
            continue
        processes[pid] = (parent, rss_kib)

    included = {os.getpid()}
    changed = True
    while changed:
        changed = False
        for pid, (parent, _rss) in processes.items():
            if parent in included and pid not in included:
                included.add(pid)
                changed = True
    rss_mib = sum(processes[pid][1] for pid in included if pid in processes) / 1024

    if sys.platform == "darwin":
        total_bytes = int(
            subprocess.check_output(
                ["sysctl", "-n", "hw.memsize"], text=True, timeout=5
            ).strip()
        )
    else:
        with open("/proc/meminfo", encoding="ascii") as handle:
            total_kib = next(
                int(line.split()[1])
                for line in handle
                if line.startswith("MemTotal:")
            )
        total_bytes = total_kib * 1024
    return rss_mib, total_bytes / (1024 * 1024), len(included)


def log_memory_usage() -> None:
    """Log RSS for the bot and its OCR helper children, as share of physical RAM."""
    try:
        rss_mib, total_mib, process_count = _process_memory_snapshot()
        percent = rss_mib / total_mib * 100 if total_mib else 0.0
        print(
            f"内存占用:进程树 RSS {rss_mib:.0f} MiB / 物理内存 "
            f"{total_mib:.0f} MiB ({percent:.1f}%),"
            f"包含主程序及 {max(0, process_count - 1)} 个子进程",
            flush=True,
        )
    except (OSError, ValueError, StopIteration, subprocess.SubprocessError) as exc:
        print(f"内存占用采样失败:{exc}", flush=True)


@dataclass
class MatchEntryTracker:
    """Keep a live match latched across unverified overlays and transitions."""
    active: bool = False
    armed: bool = False

    def step(self, frame: Frame) -> bool:
        name=str((frame.screen or {}).get("name") or "")
        rule=getattr(frame,"rule",None)
        phase=getattr(rule,"label",None)
        round_=frame.round
        settled=bool(getattr(rule,"settlement_confirmed",False))
        confirmed_replay=(name=="局外·名次一览" and getattr(rule,"replay_point",None) is not None)
        confirmed_lobby=(name=="局外·大厅" and getattr(rule,"start_point",None) is not None)
        if settled or confirmed_replay or confirmed_lobby:
            self.active=False
            self.armed=False
        if self.active:
            return False
        if frame.state in {STATE_PREP,STATE_BATTLE} and round_ is not None and round_>1:
            self.active=True  # attaching to an existing match is not a new match
            self.armed=False
            return False
        if (name in {"局外·匹配成功","局外·正在匹配","局外·开始匹配"} or
                phase in {"局外-开始匹配","局外-匹配中","局外-匹配成功"}):
            self.armed=True
            return False
        verified_loading = (frame.state == STATE_PREGAME and name == "对局准备·加载中"
                            and phase == "对局准备-加载中"
                            and getattr(rule,"loading_evidence",None)
                            in {"已核验的加载页样图","禁用提示与两排阵容卡边缘"})
        new = (name=="对局准备·角色选择" or verified_loading or
               self.armed and (name in {"对局准备·加载中","对局准备·等待开局","对局准备·对局开始"}
                                or (frame.state==STATE_PREP and round_==1)))
        if new:
            self.active=True
            self.armed=False
            return True
        vote=getattr(frame,"visual_vote",{})
        if frame.state in {STATE_PREP,STATE_BATTLE} and (
                round_ is not None or vote.get("board_context",{}).get("confirmed")):
            self.active=True
        return False


# A completed recognition may need one full foreground-validation cycle
# before the strategy can consume it. Bound both total age and distance from
# that independently checked screenshot, in addition to the last input.
ALI_WORKER_MAX_AGE = 1.50
ALI_WORKER_MAX_FRAME_GAP = .75


def _ali_worker_scene_key(frame):
    if (frame.state not in (STATE_PREP,STATE_BATTLE) or frame.screen is not None
            or getattr(frame,"scene_hold",False)
            or getattr(frame.rule,"selection_kind",None) is not None):
        return None
    return frame.state,frame.round,getattr(frame.rule,"shop_open",None),frame.view.size


def _ali_worker_stabilize_round(frame, tracker):
    """Stabilize before computing the mailbox key. Do not reuse other frame fields."""
    rule=getattr(frame,"rule",None)
    name=(getattr(frame,"screen",None) or {}).get("name")
    if (getattr(rule,"settlement_confirmed",False)
            or name=="局外·名次一览" and getattr(rule,"replay_point",None) is not None
            or name=="局外·大厅" and getattr(rule,"start_point",None) is not None):
        tracker.reset()
        return
    if _ali_worker_scene_key(frame) is not None:
        frame.raw_round=frame.round
        frame.round=tracker.read(frame.raw_round)


def _ali_worker_recognize(frame, config, slots, reader, want_upgrade, price_for, special_cards_for):
    """All coordinates and recognized fields belong to this exact screenshot."""
    frame._ali_worker_owned=True
    start=time.perf_counter()
    combat = frame.state==STATE_BATTLE
    data=read_board_frame(frame,config,slots,stabilize_bench=False,
                          fast_level=getattr(reader,"fast_level",None),
                          fast_upgrade=getattr(reader,"fast_upgrade",None) if want_upgrade and not combat else None,
                          fast_energy=getattr(reader,"fast_energy",None),
                          resolve_bench=None if combat else special_cards_for)
    frame._ali_seen_shop_prices = {
        row["slot"]: price_for(frame,row) for row in data.shop_cards
        if row.get("slot") and row.get("name") and row["name"]==row.get("match_name")
        and float(row.get("score") or 0)>=ali.SHOP_ACCEPT_SCORE
        and action_regions.card_bounds(row) is not None
    }
    log_timing(f"耗时[战场识别线程]:{time.perf_counter()-start:.3f}秒；"
               f"截图至发布 {wa.monotonic_shared()-frame.capture_stamp:.3f}秒")
    return frame


def _ali_scan_owned(player, reader, tracker, config, slots, stop, *, initial_battle=False):
    """Battlefield owns capture + classification + board data until a result or handback.

    The caller waits on the scanner condition and is not capturing concurrently.
    No actions are sent here. Combat publishes the current shop snapshot too;
    the main strategy is limited to the verified shop-only branch.
    """
    last_battle = player.battle_round if initial_battle else None
    while not stop.is_set():
        try:
            frame = Frame(player.execute, capture_only=True)
        except FramePending:
            stop.wait(.012)
            continue
        if frame.capture_stamp < max(wa.capture_deadline(), wa.last_input_stamp()):
            continue
        started = time.perf_counter()
        # Prefer actual HUD/clover and same-frame scene templates. The previous
        # accepted round is only a fallback for an obscured banner.
        if (backs := state_rules.talent_back_result(frame.view)) is not None:
            frame.apply_scene(Scene(None, STATE_TALENT, None, backs, {}))
            return frame
        scene = reader.scan_board(frame.view, tracker.value)
        log_timing(f"耗时[战场线程场景判定]:{time.perf_counter()-started:.3f}秒")
        if scene is None or not _heartbeat_board(scene):
            frame._ali_scan_handback = True
            return frame
        frame.apply_scene(scene)
        _ali_worker_stabilize_round(frame, tracker)
        if frame.state == STATE_BATTLE:
            if last_battle == frame.round and not frame.visual_vote.get("combat_shop_verified"):
                # A legacy reader without explicit shop evidence is still
                # observation-only. Never infer its shop from prior results.
                player._ali_observe_battle(frame)
                continue
            _ali_worker_recognize(frame,config,slots,reader,False,
                                  player.shop_price,player._ali_resolve_targetless_bench)
        else:
            want_upgrade = (player._ali_upgrade_due(player.level)
                            or player._ali_upgrade_sent is not None or bool(player.pending_buys))
            _ali_worker_recognize(frame,config,slots,reader,want_upgrade,
                                  player.shop_price,player._ali_resolve_targetless_bench)
        # Never send a result for an image captured before the last action,
        # and do not replay a slow recognition as a fresh actionable frame.
        if (frame.capture_stamp < max(wa.capture_deadline(),wa.last_input_stamp())
                or wa.monotonic_shared()-frame.capture_stamp > ALI_DIRECT_MAX_AGE):
            log_timing("战场扫描：本次结果过期，重新截图")
            continue
        frame._ali_direct_board = True
        log_timing(f"耗时[战场扫描截图至结果]:{wa.monotonic_shared()-frame.capture_stamp:.3f}秒")
        return frame
    raise FramePending("战场扫描已停止")


ALI_DIRECT_MAX_AGE = .75


def _dispatch_current_scene(player, frame):
    """Use only this frame's confirmed scene; never route from a heartbeat payload."""
    if getattr(frame,"scene_hold",False) or getattr(frame.view,"_wxq_consumed_frame",False):
        return
    if getattr(frame,"_ali_direct_board",False) and (
            frame.capture_stamp < max(wa.capture_deadline(),wa.last_input_stamp())
            or wa.monotonic_shared()-frame.capture_stamp > ALI_DIRECT_MAX_AGE):
        timing.note_wait("战场结果已过期，等待新帧")
        return
    reader = getattr(player,"ali_battlefield_reader",None)
    worker = vars(player).get("ali_recognition_worker")
    if worker is not None and frame.state in (STATE_PREP,STATE_BATTLE):
        key=_ali_worker_scene_key(frame)
        if key is None:
            return
        want_upgrade=(player._ali_upgrade_due(player.level)
                      or player._ali_upgrade_sent is not None or bool(player.pending_buys))
        worker.submit(frame.capture_stamp,key,(frame,want_upgrade))
        current=frame.capture_stamp
        now=wa.monotonic_shared()
        frame=worker.take(newer_than=max(wa.capture_deadline(),wa.last_input_stamp(),
                                         now-ALI_WORKER_MAX_AGE,current-ALI_WORKER_MAX_FRAME_GAP),
                          not_after=current,key=key)
        if frame is None:
            timing.note_wait("识别线程尚无未使用的新战场结果")
            return
        log_timing(f"耗时[识别帧→策略取用]:{wa.monotonic_shared()-frame.capture_stamp:.3f}秒")
    if reader is not None and lineups.ali_mode:
        if frame.state == STATE_BATTLE:
            player._ali_observe_battle(frame)
        elif frame.state in (STATE_TALENT,STATE_AUCTION,STATE_PREGAME,STATE_LOBBY):
            player._ali_after_battle = None  # these can change inventory or end the match
    if frame.state == STATE_PREP:
        player.prep_step(frame)
    elif frame.state == STATE_BATTLE:
        if reader is not None and lineups.ali_mode:
            player._ali_combat_shop(frame)
        else:
            player.prep_step(frame, allow_deploy=False)
    elif frame.state == STATE_TALENT:
        player.talent_step(frame)
    elif frame.state == STATE_AUCTION:
        player.auction_step(frame)
    elif frame.state in (STATE_PREGAME, STATE_LOBBY):
        player.outside_step(frame)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按策略自动打一局王者万象棋。")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="真正发送鼠标事件。")
    mode.add_argument("--observe", action="store_true", help="手动对局旁观，只识别和记录，不发送输入。")
    parser.add_argument(
        "--ali-replay", metavar="局面JSON或截图",
        help="使用独立阿离策略做离线回放；不捕获画面、不点击、不加载现有主阵容。",
    )
    parser.add_argument("--ali-battlefield", action="store_true",
                        help="阿离心跳确认棋盘后，同帧只读战场信息，不改变策略。")
    parser.add_argument("--ali-battlefield-root", type=Path, help="战场识别工程路径")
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
    parser.add_argument(
        "--timing-log", type=int, choices=(0, 1, 2, 3), default=1,
        help="耗时日志：0 关闭，1 只写日志（默认），2 只打印，3 两边都输出。",
    )
    parser.add_argument("--ali", action="store_true", help="启用伞阿离识别与策略。")
    parser.add_argument("--mirror-replay", metavar="局面JSON",
                        help="镜三分倒转离线回放，仅输出建议，不截图、不点击。")
    parser.add_argument("--ali-maple-click", action="store_true",
                        help="单独启用阿离右侧踏叶摘星；只有专属面板和牌名都确认才点。")
    parser.add_argument("--ali-confirm", type=Path, help="读取阿离当前回合的一次性确认 JSON")
    args = parser.parse_args(argv)
    if args.ali_battlefield and not args.ali:
        parser.error("--ali-battlefield 只能与 --ali 一起使用")
    if args.ali_battlefield_root is not None and not (args.ali_replay or args.ali_battlefield):
        parser.error("--ali-battlefield-root 需要 --ali-replay 或 --ali-battlefield")
    if args.ali_battlefield and os.environ.get("WXQ_STATE_HEARTBEAT", "1") == "0":
        parser.error("--ali-battlefield 需要启用状态心跳（WXQ_STATE_HEARTBEAT）")
    if args.ali_confirm and not args.ali:
        parser.error("--ali-confirm 只能与 --ali 一起使用")
    if args.observe and (args.ali_maple_click or args.ali_replay or args.mirror_replay):
        parser.error("--observe 用于实机旁观，不能与自动点枫舞或离线回放同用。")
    if args.ali_maple_click and not args.ali:
        parser.error("--ali-maple-click 只能与 --ali 一起使用。")
    if args.mirror_replay is not None:
        if args.execute or args.ali or args.ali_replay is not None:
            parser.error("--mirror-replay 不能与 --execute、--ali 或 --ali-replay 同用。")
        from wanxiangqi.mirror_strategy import main as mirror_replay
        return mirror_replay([args.mirror_replay])
    if args.ali_replay is not None:
        if args.ali:
            parser.error("--ali 与 --ali-replay 只能选择一个")
        if args.execute:
            parser.error("--ali-replay 仅用于离线，不能与 --execute 同用。")
        from wanxiangqi.ali_strategy import main as ali_replay
        replay_args = [args.ali_replay]
        if args.ali_battlefield_root is not None:
            replay_args += ["--ali-battlefield-root", str(args.ali_battlefield_root)]
        return ali_replay(replay_args)
    lineups.ali_mode = args.ali
    timing.TIMING_LOG_MODE = args.timing_log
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

    global _ali_player_hud_reader, _ali_current_board_reader
    _ali_player_hud_reader = None
    _ali_current_board_reader = None
    read_battlefield = None
    if args.ali_battlefield:
        from wanxiangqi.ali_image_replay import heartbeat_reader
        start = time.monotonic()
        print("阿离战场识别：正在预加载模板，尚未开始操作…",flush=True)
        try:
            read_battlefield = heartbeat_reader(sys.modules[__name__], args.ali_battlefield_root)
            _ali_player_hud_reader = getattr(read_battlefield,"player_hud",None)
            _ali_current_board_reader = getattr(read_battlefield,"fast_current_board",None)
        except (OSError, ValueError, ImportError, RuntimeError) as exc:
            print(f"阿离战场识别初始化失败：{exc}",flush=True)
            parser.error(f"阿离战场识别初始化失败：{exc}")
        print(f"阿离战场识别：模板已就绪（{time.monotonic()-start:.1f} 秒）",flush=True)
        stages=getattr(read_battlefield,"preload_report",{}).get("stages_ms",{})
        if stages:
            costs="、".join(f"{name}={ms/1000:.2f}s" for name,ms in
                          sorted(stages.items(),key=lambda x:-x[1]))
            print(f"阿离模板预热分项：{costs}",flush=True)

    if args.execute:
        print("阿离商店：使用本帧已识别槽位，不做二次牌名验帧" if args.ali else
              "动作前二次验帧：仅商店购买（牌名模板）",flush=True)
        wa._require_executable()
        wa._focus_window(wa.WINDOW_OWNER, "activate", required=True)

    player = Player(args.execute, args.level or 1, bool(args.level))
    player.ali_battlefield_reader = read_battlefield
    if args.ali and args.execute:
        player.talk("阿离：本次启动前购买次数不明，从 0 张开始累计；每次新局重置")
    player.ali_confirm_path = args.ali_confirm
    player.ali_confirm_after = time.time_ns()
    # 商店卡识别器冷启动约 15 秒：开局前先初始化，别卡在第一次商店帧。
    print("商店识别器:初始化中…", flush=True)
    from wanxiangqi_shop_verify import warm_templates
    warm_templates()  # No template-file access on the purchase path.
    if not getattr(read_battlefield,"shared_bench_module",False):
        _warm_bench_recognition(shop_card_recognizer())
    if args.execute:
        wa.enable_match_journal()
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
    last_observation = None
    observed_round = None
    match_entry = MatchEntryTracker()
    count = 0
    last_unknown_saved = None
    next_memory_sample = time.monotonic() + 120.0
    capture_retry = _CaptureRetry()
    idle_since = time.monotonic()
    recognition=None  # compatibility path only; live Ali uses exclusive scanner
    stable_round=None
    scanner=None
    scanner_owned=False
    battle_owner=[False]
    if read_battlefield is not None and not (args.observe or args.once or args.frames):
        from wanxiangqi.battlefield_scan import BattlefieldScanner
        from wanxiangqi.latest_recognition import StableRound
        stable_round=StableRound()
        config,slots=player.config,player.shop_slots()
        scanner=BattlefieldScanner(
            lambda stop: _ali_scan_owned(player,read_battlefield,stable_round,config,slots,stop,
                                         initial_battle=battle_owner[0]))
    heartbeat_reader = read_battlefield if scanner is None else None
    heartbeat = (SceneHeartbeat(_read_scene_background, _heartbeat_board,
                                clock=wa.monotonic_shared, log=log_timing,
                                read_battlefield=heartbeat_reader,
                                battlefield_check=_ali_battlefield_board if heartbeat_reader is not None else None,
                                wake_on_change=bool(args.ali_battlefield))
                 if (read_battlefield is not None or
                     (args.execute and not args.once and not args.frames
                      and os.environ.get("WXQ_STATE_HEARTBEAT", "1") != "0")) else None)

    def pace(frame_started: float) -> None:
        """2026-12-06 用户要求删除所有 sleep：不再限制帧间隔，立刻进入下一帧。"""

    try:
        while True:
            if time.monotonic() >= next_memory_sample:
                log_memory_usage()
                next_memory_sample = time.monotonic() + 120.0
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
            frame_read_started=time.monotonic()
            try:
                if scanner is not None and scanner_owned:
                    frame = scanner.take()
                    if getattr(frame,"_ali_scan_handback",False):
                        scanner_owned=False
                        battle_owner[0]=False
                        log_timing("战场线程交回主线程：本帧需要完整场景识别")
                        # Classify this very screenshot, not another frame.
                        frame.classify_scene(heartbeat)
                    else:
                        log_timing(f"耗时[战场结果→策略取用]:{wa.monotonic_shared()-frame.capture_stamp:.3f}秒")
                else:
                    frame = Frame(False, heartbeat=heartbeat, observe=True) if args.observe else Frame(args.execute, heartbeat=heartbeat)
            except FramePending:
                timing.note_wait("等待新的游戏截图")
                count -= 1
                if (args.once or args.frames) and time.monotonic() - idle_since >= 12.0:
                    print("12 秒未收到可处理的新帧，结束有限帧测试。", flush=True)
                    break
                # No capture wait or OCR on a stale frame. Yield briefly so
                # the empty mailbox does not busy-spin and compete with SCK.
                time.sleep(.15 if args.observe else .012)
                continue
            except Exception as exc:  # 窗口被切走等
                capture_retry.failed(exc, single=args.once)
                if args.once:
                    break
                continue
            timing.note_frame(frame,time.monotonic()-frame_read_started)
            if stable_round is not None and not getattr(frame,"_ali_direct_board",False):
                _ali_worker_stabilize_round(frame,stable_round)
            capture_retry.recovered()
            idle_since = time.monotonic()
            if getattr(frame,"_ali_direct_board",False) and (
                    frame.capture_stamp < max(wa.capture_deadline(),wa.last_input_stamp())
                    or wa.monotonic_shared()-frame.capture_stamp > ALI_DIRECT_MAX_AGE):
                timing.note_wait("战场结果已过期，跳过所有动作")
                continue
            if args.execute:
                label=(frame.screen or {}).get("name") or frame.state
                wa.set_action_context(f"第{max(1, getattr(frame,'round',None) or player.rounds)}回合 {label}")
            if args.observe:
                scene = (frame.screen or {}).get("name") or frame.state
                if frame.state == STATE_LOBBY:
                    observed_round = None
                if frame.round and (observed_round is None or observed_round <= frame.round <= observed_round + 2):
                    observed_round = frame.round
                auction_visible = frame.state in (STATE_AUCTION, scene_bridge.AUCTION_WAIT)
                offers = ()
                price = None
                if auction_visible and not getattr(frame, "scene_hold", False):
                    cards = wa.read_auction_cards(frame.view, player.config, player.catalogs)
                    offers = tuple(player._auction_label(card) for card in cards)
                    if offers:
                        price = wa.read_bid_price(frame.view, player.config)
                observation = (scene, observed_round, offers, price)
                if observation != last_observation:
                    message = f"旁观：{scene}"
                    if observed_round is not None:
                        message += f" · 第{observed_round}回合"
                    if auction_visible:
                        message += f" · 拍卖候选 {'、'.join(offers) or '未识别'}"
                        if price is not None:
                            message += f" · 按钮下一口价 {price} 能量"
                        if args.ali and offers:
                            advice = ali.choose(dict(phase="auction", round=observed_round, offers=list(offers)))
                            message += f" · {advice['reason']}"
                            if advice.get("card"):
                                message += f" · 建议 {advice['card']}"
                            if (cap := advice.get("suggested_bid_cap")) is not None:
                                message += f" · 参考上限 {cap} 能量"
                    player.talk(message)
                    last_observation = observation
                if args.once:
                    break
                pace(frame_started)
                continue
            if getattr(frame, "scene_hold", False):
                timing.note_wait("等待心跳确认新场景")
                # No branch (including popup/key recovery) may use cached coordinates.
                if args.once:
                    break
                continue
            if frame.state == ali_observation.MAPLE_STATE:
                player._ali_maple_clear_streak = 0
                player.ali_maple_choice_step(frame, enabled=args.ali_maple_click or args.execute)
                last_state = frame.state
                if args.once:
                    break
                pace(frame_started)
                continue
            if getattr(player, "_ali_maple_latched", False):
                # An unreadable transition is not proof the panel closed.
                stable = (frame.state in (STATE_PREP, STATE_BATTLE) and frame.screen is None
                          and getattr(frame, "round", None) is not None)
                if stable:
                    player._ali_maple_clear_streak = getattr(player, "_ali_maple_clear_streak", 0) + 1
                else:
                    player._ali_maple_clear_streak = 0
                if player._ali_maple_clear_streak >= 2 or (
                        frame.screen is not None and frame.state in (STATE_LOBBY, STATE_PREGAME)):
                    player._ali_maple_latched = False
            if frame.state not in (STATE_LOBBY, STATE_PREGAME):
                player.outside_last = None
            if args.execute:
                stage=str((frame.screen or {}).get("name") or "")
                round_id=max(player.rounds,getattr(frame,"round",None) or 0)
                scope=("outside",stage) if frame.state in (STATE_LOBBY,STATE_PREGAME) else ("match",round_id)
                frame_guard.set_rejection_scope(scope)
            # This foreground overlay is translucent and can otherwise fall
            # through as battle, board-wait, or an unrecognized scene.
            try:
                if (not getattr(frame,"_ali_direct_board",False) and player.xiangxiang_choice_step(frame)):
                    if args.once:
                        break
                    continue
            except (RuntimeError, ValueError, KeyError, OSError) as exc:
                player.talk(f"香香强化本帧未处理：{exc}")
                if args.once:
                    break
                continue
            if player._apply_action_recovery(frame):
                if args.once:
                    break
                continue
            if player._apply_talent_space(frame):
                if args.once:
                    break
                continue
            if ((getattr(frame, "screen", None) or {}).get("name") == "局内·阵容预选"
                    and player.handle_opening_lineup(frame)):
                if args.once:
                    break
                continue
            if player.wait_for_manual_chessmaster(frame, match_entry):
                if args.once:
                    break
                pace(frame_started)
                continue
            if isinstance(getattr(player, "_effect_followup", None), tuple):
                try:
                    handled = player.advance_effect_followup(frame)
                except (RuntimeError, ValueError, KeyError, OSError) as exc:
                    player.talk(f"锦囊后续暂未核实：{exc}")
                    handled = True
                if handled:
                    if args.once:
                        break
                    continue
            if frame.state == state_rules.ROUND_CONFIRMATION:
                if not player._blocked(state_rules.ROUND_CONFIRMATION):
                    player._block(state_rules.ROUND_CONFIRMATION, 3.0)
                    player.talk("当前回合确认：等待回合面板关闭")
                if args.once:
                    break
                pace(frame_started)
                continue
            if frame.state in state_rules.REVIEW_WAIT_STATES or frame.state in scene_bridge.WAIT_STATES:
                timing.note_wait(f"等待画面恢复：{frame.state}")
                if not player._blocked(frame.state):
                    player._block(frame.state, 3.0)
                    if frame.state == scene_bridge.BOARD_WAIT:
                        player.talk(f"{frame.state}：本帧缺少阶段证据，暂不操作")
                        vote = getattr(frame, "visual_vote", {})
                        context = vote.get("board_context", {})
                        hits = "、".join(context.get("matched", ())) or "无"
                        vetoes = "、".join(vote.get("vetoes", ())) or "无"
                        player.talk(f"棋盘证据：{context.get('votes', 0)}/5（{hits}）；阶段否决：{vetoes}")
                        if lineups.ali_mode and args.execute and not player._blocked("棋盘阶段待确认留图"):
                            player._block("棋盘阶段待确认留图", 30.0)
                            try:
                                wa.save_new_screen(frame.view, "棋盘阶段待确认")
                            except OSError:
                                pass
                    else:
                        player.talk(f"{frame.state}：等待画面恢复")
                if args.once:
                    break
                pace(frame_started)
                continue
            if frame.state == scene_bridge.SELECTION:
                # 已确认前景是锦囊选择，只让原有的选项识别与确认处理它；
                # 即使暂时读不到牌，也不落到买牌、准备或未知弹窗兜底。
                player.safe_selection_step(frame)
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
            #    无明确目标就等下一帧。
            #
            # 拍卖进行时也常常没有回合号:顶栏会被"拍卖开启"横幅盖住,而
            # 拍卖画面本身又没有可认的按钮文字,于是同样落进这里。拍卖不能
            # 等--一等就整场不竞价(23:26 那一场就这么漏掉了),所以
            # classify 认成拍卖的帧照常交给 auction_step。
            unknown = (not (frame.state == STATE_PREP and
                            scene_bridge.prep_route_clear(getattr(frame, "visual_vote", {})))
                       and is_unknown_frame(frame.round, frame.screen, frame.state, frame.view))
            if unknown:
                # 同一帧只执行一次 OCR。首帧就检查结算状态，不发送盲按键。
                try:
                    actions = unknown_screen_actions(frame.view)
                except (RuntimeError, ValueError, OSError) as exc:
                    actions = []
                    player.talk(f"未识别画面：按钮检测失败，{exc}")
                # 先认"是不是结算页":这一屏右下角是"继续观战",绝不能当成普通
                # 弹窗去点。要点东西之前一定当场再认一次(上一次读数可能是两秒
                # 前的旧画面)。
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
                    found = find_text_button(frame.view,("现在退出","立即结算"))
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
                        player.click(frame, point, matched_word, verify=False)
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
                        player.click(frame,point,matched_word,verify=False)
                    if args.once:
                        break
                    pace(frame_started)
                    continue
                else:
                    # 窗口比例不对时，游戏会把顶部 HUD 和底部备战席裁掉，
                    # 任何识别都无从谈起：只提示一次，不再每帧按 ESC+空格。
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
                    unknown_key = wa.screen_key(frame.view)
                    if unknown_key != last_unknown_saved:
                        wa.save_new_screen(frame.view, "未识别画面")
                        last_unknown_saved = unknown_key
                    if any(a.get("action_bbox") for a in actions):
                        _dispatch_unknown(player, frame, actions)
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
                and player.safe_selection_step(frame)
            ):
                if args.once:
                    break
                pace(frame_started)
                continue
            # 进入战斗后会弹出"官方/玩家/我的"阵容预选面板(2026-11-29
            # 实机第 1、2 回合都有):顶栏还在走秒,左侧面板盖住战场,很
            # 容易被当成"战斗"画面什么都不做。它不是对战画面,点战场空白
            # 处关掉即可。
            lineup_open = False if getattr(frame,"_ali_direct_board",False) else pregame_lineup_panel(frame.state, frame.view)
            label = (
                "战斗·阵容预选"
                if lineup_open
                else (str(frame.screen["name"]) if frame.screen else frame.state)
            )
            if match_entry.step(frame):
                player.start_match()
                if stable_round is not None:
                    stable_round.reset()
                    if hasattr(frame,"raw_round"):
                        frame.round=stable_round.read(frame.raw_round)
            if args.execute and frame.state in (STATE_PREP,STATE_BATTLE):
                wa.start_match_journal(attached=True)
                wa.observe_match_round(frame.round,frame.state)
            player.observe_lineup_ban(frame, label)
            wa.set_action_context(f"第{max(1, getattr(frame,'round',None) or player.rounds)}回合 {label}")
            if label != last_state:
                print(f"状态:{label}", flush=True)
                loading_evidence = getattr(getattr(frame, "rule", None), "loading_evidence", None)
                if loading_evidence:
                    print(f"加载判据:{loading_evidence}", flush=True)
                # 离开强化选择就重新计时:下一轮再进来算新的停留。
                player.talent_screen_since = 0.0
                if last_state == STATE_AUCTION and frame.state != STATE_AUCTION:
                    # 离开拍卖才清空"本场已放弃"和我们自己的出价记录。
                    player.auction_skip.clear()
                    player.auction_seen_slots.clear()
                    player.auction_probe_at.clear()
                    player.auction_raise_active = None
                    player._auction_target = None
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
                    if stable_round is None and start is not None and player.rounds <= start:
                        player.rounds = start + 1
                        player.talk(
                            f"提示:战斗期回合号未递增(读数被特效挡),"
                            f"补记为第{player.rounds}回合"
                        )
                    player.battle_round = None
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
            if scanner is not None and _ali_worker_scene_key(frame) is not None:
                if not scanner_owned:
                    log_timing("战场线程接管：直接循环截图与识别")
                    if heartbeat is not None:
                        heartbeat.reset()
                scanner_owned=True
                battle_owner[0]=(frame.state==STATE_BATTLE)
                if battle_owner[0] and player.battle_round is None:
                    player.battle_round=frame.round
            try:
                # Main only receives emitted ready/transition frames. On first
                # entry let the scanner fetch a fresh prep frame rather than
                # sending actions based on the entry screenshot.
                if not (scanner_owned and not getattr(frame,"_ali_direct_board",False)
                        and frame.state==STATE_PREP and not getattr(frame,"_ali_scan_handback",False)):
                    _dispatch_current_scene(player, frame)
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
        if args.execute:
            wa.finish_match_journal(reason="interrupted")
        if scanner is not None:
            scanner.close()
        if recognition is not None:
            recognition.close()
        if heartbeat is not None:
            heartbeat.close()
        # 最后一个动作可能还没等到下一帧(--once、退出、出错):把"后"图补上。
        wa.flush_pending_after_shot(allow_capture=_take_live_frame is None)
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
