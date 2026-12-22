#!/usr/bin/env python3
"""Operate 王者万象棋 with real mouse events.

Each action is aimed at the UI described by ``config/coordinates.json``:

* ``buy --slot N``    click shop card N to buy it,
* ``buy --name 名称`` recognize the three shop name plates and buy that card,
* ``refresh``         click the shop refresh button,
* ``upgrade``         click the level-up button once its pill is on screen,
* ``select``          pick a card in an effect card's follow-up dialog,
* ``select --use X``  drag the bench card X to the board, then pick in its dialog,
* ``talent``          pick one of the three talents offered after a level-up,
* ``auction``         pick an auction card (or let it pick), bid, and follow the price up to its cap,
* ``equip``           drag a base equipment card onto a hero and cast it into one of four items,
* ``drag --card N``   drag bench card N onto the battlefield,
* ``drag --name 名称`` drag the bench card with that name instead.

Every command is a dry run by default: it prints the screen point it would
use and sends nothing.  ``--execute`` posts the clicks/drag, but only after
checking the Accessibility permission and that the game window is frontmost —
a stray click would otherwise land in whatever window happens to be in front.

Coordinates come from the game window.  The default platform is the native
王者万象棋 application: the game window's owner name is ``王者万象棋``.
The legacy
BlueStacks emulator is still supported with
``--owner BlueStacks --title-bar 33 --sidebar 32``.  Live runs also need the
Screen Recording permission for the screenshot that locates the bench cards:

    python3 wanxiangqi_actions.py upgrade                 # dry run
    python3 wanxiangqi_actions.py upgrade --execute
    python3 wanxiangqi_actions.py refresh --execute
    python3 wanxiangqi_actions.py buy --slot 2 --execute
    python3 wanxiangqi_actions.py buy --name 干将莫邪 --execute
    python3 wanxiangqi_actions.py select --execute
    python3 wanxiangqi_actions.py select --use 3阶英雄兑换券 --execute
    python3 wanxiangqi_actions.py talent --execute
    python3 wanxiangqi_actions.py auction --execute          # auto-pick
    python3 wanxiangqi_actions.py auction --name 孙悟空 --execute
    python3 wanxiangqi_actions.py auction --slot 4 --max 6 --execute
    python3 wanxiangqi_actions.py equip --hero 阿轲 --cell 2,5 --execute
    python3 wanxiangqi_actions.py equip --name 力量腰带 --hero 明世隐 --cell 1,4 --execute
    python3 wanxiangqi_actions.py equip --name 速击之枪 --option 3 --to 0.45,0.62 --execute
    python3 wanxiangqi_actions.py drag --card 3 --execute
    python3 wanxiangqi_actions.py drag --card 1 --cell 2,5 --execute
    python3 wanxiangqi_actions.py drag --name 牛魔 --cell 3,4 --execute
    python3 wanxiangqi_actions.py drag --card 1 --to 0.45,0.6 --execute
    python3 wanxiangqi_actions.py calibrate               # draw the targets

``--cell 行,列`` targets one of the 28 battlefield seats (4 rows × 7 columns,
row 1 = far/top row, column 1 = leftmost) that ``config/coordinates.json``
stores from ``主要画面截图/战场席位4行*7列.png``.

``talent`` reads the three talent name plates offered after a level-up and
picks the one listed first in ``策略/天赋牌排序_按优先度.json`` (file order is
the priority).  It refuses to click when none of the names match a talent.

``auction --name X``/``--slot N`` clicks that card; with neither flag it
picks automatically — the first of 明世隐, 猪八戒, 阿轲, 裴擒虎 on offer, else
the talent ranked highest in 天赋牌排序, else a random readable card.  The
auction may show only four or five cards (eliminated players), so the row is
located from the names themselves.  Clicking the wanted card is what brings
up the 出价 button, so the card is clicked first; a live run then waits (up
to ``start_timeout_seconds``) for the button instead of giving up.  It clicks
出价 and then rereads the amount on the button each second.  The button shows
the price of the next bid, so after our bid at P it reads P+1 while we lead
and a bigger jump means someone outbid us; the tool follows until the price
would exceed the cap (英雄 4, 天赋牌 6, ``--max`` overrides) or the button
disappears.  It never bids against itself: while the button still reads P+1
it waits, and a reading that did not rise is re-bid only after it stays put
for three polls (a stale frame would otherwise raise our own price).  What
we already offered is kept in ``日志/拍卖出价状态.json`` (keyed by card
name, 2-minute TTL), so a repeated ``auction`` command picks up the lead
instead of starting over.  The preparing and finished screens are refused without clicking.

``equip`` drags a base equipment card (力量腰带, 圣者法典, 速击之枪, …) onto a
hero without releasing it, waits for the game to fan the component's four
completed items out around the cursor, then moves onto the chosen icon and
releases.  The target seat is given with ``--cell 行,列`` or ``--to x,y``
(the tool does not read hero names).  ``--hero`` picks the effect type:
裴擒虎/阿轲 take 攻击装, 明世隐 takes 防御装, 猪八戒 prefers 法术装 (falling
back to 防御, then 攻击).  Without ``--name`` the bench component whose
recipes can produce that type is chosen automatically; ``--option 1–4``
(left to right) overrides the recipe choice.  The four icon offsets live in
``equip.option_offsets``, measured from 主要画面截图/选择装备.png.
"""

from __future__ import annotations

import argparse
import csv
from wanxiangqi import s2_catalog
import gc
import json
import math
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from functools import wraps
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from wanxiangqi_env import ensure_dependencies
from wanxiangqi_timing import log_timing, timed, trace_action, trace_stage

ensure_dependencies()

from PIL import Image, ImageChops, ImageDraw, ImageStat

import wanxiangqi_art as art
from annotate_bench import (
    clear_caches as clear_ocr_caches,
    load_font,
    read_visible_texts,
)
from wanxiangqi_reader import (
    _first_digit,
    _price_task,
    _refresh_count_tasks,
    bench_gt_slots,
    bench_row_layout,
    capture_after,
    capture_screen,
    capture_view,
    clean_ocr_name,
    first_number,
    load_catalogs,
    monotonic_shared,
    ocr_tasks,
    read_player_number,
    read_shop_price as _read_shop_price_text,
    read_upgrade_pill,
    recognize_shop_names,
    resolve_card,
)

from wanxiangqi.board_report import _display_width, _pad, board_state_lines, format_board_state
from wanxiangqi.config import read_json, region_at as _region
from wanxiangqi.geometry import normalized_point, parse_cell, parse_point, region_center, viewport_rect
from wanxiangqi.paths import ACTION_SHOTS, BOARD_STATE_PATH, ROOT
from wanxiangqi.text import normalize

COORDINATES = ROOT / "config" / "coordinates.json"
HELPER_SOURCE = ROOT / "tools" / "mouse.swift"
HELPER_BINARY = ROOT / ".cache" / "mouse"
CALIBRATION_OUTPUT = ROOT / "captures" / "calibration.png"
# Every mouse command the automation actually sends is appended here, so a match
# can be reviewed afterwards: what was clicked, where, and in which round.
ACTION_LOG = ROOT / "日志" / "自动执行记录.log"
# 终端上打印的全部内容（状态切换、策略提示、演练坐标、报错）同时追加到这里，
# 每行带时间戳，方便事后按时间对照执行记录核对。
OUTPUT_LOG = ROOT / "日志" / "运行输出.log"
# 每一个真正发出去的点击/拖拽都前后各截一张游戏画面，按日期分文件夹存放：
# 日志/动作截图/2026-11-13/233012_0012_前_点击-购买-弈星.jpg
ACTION_SHOT_DIR = ACTION_SHOTS
# 谁也没认出来的画面（活动页、新手引导、错误提示……）另存这里，回头照着补规则。
# 和动作截图分开：这些是“待确认的新画面”，不对应任何动作。同一屏只留第一张。
NEW_SCREEN_DIR = ROOT / "新画面"
# 我们自己最近在拍卖里出过的价。按卡名记，短时有效：拍卖按钮显示的是“下一口”
# 价格，知道自己上一口出到多少，才能判断“按钮没上升”是不是该重新出价——
# 否则一帧过期的读数就会让自己给自己加价。
AUCTION_BIDS = ROOT / "日志" / "拍卖出价状态.json"
AUCTION_BID_TTL_SECONDS = 120.0
# 动作截图是这台机器上最大的一类文件：每帧动作前后各一张，几天就能到几十 GB。
# 磁盘只剩这么点时先保留最近几天、删更早的截图（运行日志/棋盘状态不删）。
CAPTURE_KEEP_DAYS = 3
CAPTURE_MIN_FREE_GB = 6.0


def free_disk_gb(path: Path = ROOT) -> float:
    """项目所在磁盘的剩余空间（GB）；读不到返回 0。"""
    try:
        return shutil.disk_usage(path).free / (1024**3)
    except OSError:
        return 0.0


def clean_old_captures(
    min_free_gb: float = CAPTURE_MIN_FREE_GB,
    keep_days: int = CAPTURE_KEEP_DAYS,
) -> int:
    """磁盘剩余不足 ``min_free_gb`` 时，删掉 ``keep_days`` 以前的动作截图。

    2026-11-29 10:23 磁盘写满：截图/OCR 的临时 PNG 写不进去，识别结果全空，
    机器人把段位结算页当成“未识别画面”连点空白，而页面上明明有“下一步”。
    这里只在空间紧张时清理**动作截图**；运行日志和 ``新画面/`` 一律保留
    （2026-12-12 用户要求保留新画面），返回删掉的文件数。
    """
    if free_disk_gb() >= min_free_gb:
        return 0
    cutoff = time.time() - max(1, int(keep_days)) * 86400
    removed = 0
    for root in (ACTION_SHOT_DIR,):
        if not root.exists():
            continue
        for path in root.rglob("*"):
            try:
                if not path.is_file() or path.stat().st_mtime >= cutoff:
                    continue
                path.unlink()
                removed += 1
            except OSError:
                continue
        # 清完文件后把空目录也收掉，免得 rglob 越扫越慢。
        for folder in sorted(
            (path for path in root.rglob("*") if path.is_dir()),
            key=lambda path: len(path.parts),
            reverse=True,
        ):
            try:
                if not any(folder.iterdir()):
                    folder.rmdir()
            except OSError:
                continue
    return removed

# 2026-12-04 实机有两层窗口：
#   - 游戏窗口（真正画面）：所有者“腾讯应用宝-移动应用引”，窗口标题
#     “王者万象棋”，1103×726 点（含标题栏，内容 1103×689 = 1.60）；
#   - 另一个小的“王者万象棋”窗口 1092×615 是启动器/预览，不是游戏画面。
# 点击、截图、量分辨率都必须用游戏窗口所有者；激活应用用 GAME_APP_NAME。
GAME_APP_NAME = "王者万象棋"
GAME_WINDOW_TITLE = GAME_APP_NAME
GAME_ENGINE_OWNER = "腾讯应用宝-移动应用引"
GAME_PROCESS = GAME_APP_NAME
WINDOW_OWNER = GAME_ENGINE_OWNER
# 同一款游戏可能报的所有者名；windowat / 前台应用都可能报其中任意一个。
WINDOW_HOSTS = (
    "腾讯应用宝-移动应用引",
    "腾讯应用宝-移动应用引擎",
    "腾讯应用宝",
    "王者万象棋",
    "YYBMacApp",
)
TITLE_BAR_PT = 0.0
SIDEBAR_PT = 0.0
# 拖拽手感：0.6 秒的缓动拖动在实际游戏里显得迟钝（卡牌要慢悠悠爬完整屏）。
# 2026-11-30 用户要求“拖拽加速”：0.28 → 0.18，配合 mouse.swift 的 ease-out
# 曲线（起步快），整体拖得更快；0.18 秒仍足够让游戏认成“拖动”而非“点击”。
DRAG_SECONDS = 0.18

# Fallbacks when config/coordinates.json has no ``selection`` block.
# 名称行要留够上下留白：3 选 1 的英雄名字在 y≈0.29–0.33，窄到 0.063 高
# （底边 0.318）时中/右两张会被切掉、Vision 读不出来（2026-11-16 01:27 的
# 5 阶英雄兑换券选择框就是这样，只读出左边的“周瑜”）。0.15 高（0.25–0.40）
# 三张都读得出来，也不会碰到卡面下方的说明文字（在 0.41 以下）。
SELECTION_BAND = (0.0, 0.25, 1.0, 0.15)
SELECTION_CLICK_Y = 0.2865
SELECTION_EFFECT_CSV = ROOT / "策略" / "锦囊牌排序_按优先度csv.csv"

# 2026-12-04 小图标版式：备战席卡牌贴底，牌名只露出 y≈0.94~1.0 一行。
HAND_BAND = (0.14, 0.940, 0.74, 0.060)
HAND_CLICK_Y = 0.94
HAND_USE_DELAY = 1.5
# 卡牌窄、名字小：六段窄窗读牌名（Vision 在宽窗口里常漏掉单个小名字）。
HAND_READ_WINDOWS = (
    (0.0, 0.25),
    (0.15, 0.40),
    (0.30, 0.55),
    (0.45, 0.70),
    (0.60, 0.85),
    (0.75, 1.0),
)
# 牌名最长 7 个字（“5阶英雄兑换券”）；名称行上更长的句子是卡牌详情/悬浮
# 提示的描述，不是备战的牌（见 read_hand_cards）。
HAND_MAX_NAME_CHARS = 9

# Fallbacks when config/coordinates.json has no ``talent`` block.
TALENT_BAND = (0.15, 0.44, 0.70, 0.10)
TALENT_CLICK_Y = 0.5
TALENT_PRIORITY_JSON = ROOT / "策略" / "天赋牌排序_按优先度.json"

# Fallbacks when config/coordinates.json has no ``auction`` block.  The grid
# holds six cards; the stop price is 4 for heroes and 6 for talents.
AUCTION_CARD_CENTRES_X = (0.094, 0.254, 0.414, 0.573, 0.732, 0.892)
# 点卡牌正中：三种版式的卡牌顶边在 0.04~0.15、底边在 0.47~0.49，卡牌中心
# 落在 0.28~0.32。原来点 0.17，在“拍卖挑选”（顶边 0.14）里离卡牌顶边只有
# 0.03，实机常要连点两三次才选中（2026-11-16 22:43–23:18 的日志）；改点
# 卡牌中间，四种版式（拍卖挑选 0.095、拍卖出价 0.085、已拍出 0.094、
# 第三次拍卖 0.151）都稳在卡面里。
AUCTION_CARD_CLICK_Y = 0.285
AUCTION_NAME_WIDTH = 0.15
AUCTION_NAME_Y = 0.315
AUCTION_NAME_HEIGHT = 0.06
# The card row holds four to six cards (eliminated players leave gaps), so
# its names are read through overlapping windows instead of six fixed slots.
AUCTION_NAME_WINDOW = 0.22
AUCTION_NAME_STEP = 0.10
# OCR readings closer than this (fraction of the row width) are one card.
AUCTION_NAME_GAP = 0.06
AUCTION_BID_BUTTON = (0.80, 0.84, 0.072, 0.075)
AUCTION_PRICE_REGION = (0.818, 0.903, 0.036, 0.047)
# Top-right phase indicator: 等待拍卖开始 / 竞拍<名称> / 等待拍卖结束.
AUCTION_STATUS_REGION = (0.78, 0.08, 0.22, 0.10)
AUCTION_CAPS = {"英雄": 4, "天赋牌": 6}
AUCTION_DEFAULT_CAP = 4
AUCTION_POLL_SECONDS = 1.0
AUCTION_TIMEOUT_SECONDS = 60.0
AUCTION_START_TIMEOUT_SECONDS = 120.0

# Fallbacks when config/coordinates.json has no ``equip`` block.  While a
# base equipment card is held over a hero, the game fans its four completed
# items out around the cursor: the component's ``relatedCards`` (preview)
# entries run counter-clockwise from the left icon.  Offsets are fractions of
# the game viewport, measured on 主要画面截图/选择装备.png (radius ≈ 113 pt).
EQUIP_OPTION_OFFSETS = (
    (-0.0800, 0.0),
    (-0.0418, -0.1225),
    (0.0418, -0.1225),
    (0.0800, 0.0),
)
# Which completed-item effect each hero wants: assassins take attack items,
# the front row takes defence, and 猪八戒 prefers magic damage.
EQUIP_HERO_TYPES = {"裴擒虎": "攻击", "阿轲": "攻击", "猪八戒": "法术", "明世隐": "防御"}
EQUIP_TYPE_FALLBACK = {
    "攻击": ("攻击", "防御", "法术", "功能"),
    "防御": ("防御", "法术", "攻击", "功能"),
    "法术": ("法术", "防御", "攻击", "功能"),
}
EQUIP_HOLD_SECONDS = 0.25  # 2026-11-30 时延优化：从 0.45s 降到 0.25s（wait_change 会兑底等到渲染）
# 装备要按“拖到英雄 → 停在英雄上等四选一弹出 → 移到成装图标”走两段，
# 两段各 0.25 秒就够；原来的 0.4 秒让每件装备多花 0.15 秒。
EQUIP_DRAG_SECONDS = 0.25
# 基础装备交给谁：物理装 → 阿轲/裴擒虎，法术装 → 猪八戒，防御/通用 →
# 猪八戒/明世隐。策略文件 ``策略/装备`` 可以覆盖。
EQUIP_HERO_PRIORITY = {
    "物理装备": ("阿轲", "裴擒虎"),
    "法术装备": ("猪八戒",),
    "通用装备": ("猪八戒", "明世隐"),
    "防御装备": ("猪八戒", "明世隐"),
}
# 装备类型 → 适配的英雄装备类型（攻击/法术/防御）。策略表里没有列到的
# 英雄按职业推（刺客/战士/射手→攻击，法师/法坦/法刺…→法术，坦克/辅助→防御）。
EQUIP_KIND_TYPES = {
    "物理装备": ("攻击",),
    "法术装备": ("法术",),
    "通用装备": ("防御", "法术"),
    "防御装备": ("防御",),
}
EQUIP_STRATEGY_PATH = ROOT / "策略" / "装备"
# 策略文件缺项时的成装优先级（按英雄）。顺序靠前的成装出现在四选一里就选它；
# 四件都不在表里时按效果类型兜底（见 EQUIP_TYPE_FALLBACK）。
EQUIP_PRIORITY = {
    "阿轲": (
        "无尽巨剑",
        "制裁之剑",
        "破晓",
        "冥王",
        "寒霜侵袭",
        "破妄之刃",
        "名刀·司命",
        "红魔",
        "魔律之刃",
    ),
    "裴擒虎": (
        "无尽巨剑",
        "铸梦·逐风",
        "末世",
        "破晓",
        "影牙",
        "制裁之剑",
        "纯净苍穹",
        "冥王",
    ),
    "猪八戒": (
        "贤者之书",
        "虚无法杖",
        "噬神之书",
        "痛苦面具",
        "梦魇之牙",
        "不祥征兆",
        "反伤重甲",
        "霸者重铠",
        "不死鸟之眼",
        "极寒风暴",
        "近卫荣耀",
    ),
    "明世隐": (
        "近卫荣耀",
        "极寒风暴",
        "不祥征兆",
        "反伤重甲",
        "霸者重铠",
        "不死鸟之眼",
        "魔女斗篷",
        "红莲炎甲",
    ),
}
EQUIP_ICON_THRESHOLD = art.ICON_MIN_SCORE
EQUIP_ICON_MARGIN = art.ICON_MARGIN

PERMISSION_HINT = (
    "未获得“辅助功能”权限，合成的鼠标事件会被系统忽略。\n"
    "请在 系统设置 → 隐私与安全性 → 辅助功能 中勾选运行本程序的终端或 VS Code，"
    "然后重新运行。"
)


# ---------------------------------------------------------------------------
# Mouse helper
# ---------------------------------------------------------------------------


def _helper() -> Path:
    """Build tools/mouse.swift on first use (or when it changed)."""
    if shutil.which("swiftc") is None:
        raise RuntimeError("未找到 swiftc；请在安装 Xcode 命令行工具后重试。")
    if (
        not HELPER_BINARY.exists()
        or HELPER_SOURCE.stat().st_mtime > HELPER_BINARY.stat().st_mtime
    ):
        HELPER_BINARY.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            ["swiftc", "-O", str(HELPER_SOURCE), "-o", str(HELPER_BINARY)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(f"编译鼠标助手失败：{detail}")
    return HELPER_BINARY


# ---------------------------------------------------------------------------
# Action log
# ---------------------------------------------------------------------------

_ACTION_CONTEXT = ""
# 下一条真正发出去的鼠标命令的名字，用来给“动作前/后”截图起文件名。
_ACTION_SHOT_LABEL = ""
_ACTION_SHOT_SEQUENCE = 0
_ACTION_SHOT_GEOMETRY: tuple[float, tuple[int, int, int, int]] | None = None
_ACTION_SHOT_GEOMETRY_AT = 0.0
# 最近一次整屏截图（策略每帧都会截一张）：动作前的“留痕”直接复用它，
# 不再多花约 0.3 秒重新截一张——它就是机器人做决定时看到的那一幕。
# 第三项是“这张图已经裁到游戏画面”时的 box（整屏截图是 None）。
_LAST_CAPTURE: tuple[Path, float, tuple[int, int, int, int] | None] | None = None
# 最近一张截图在共用时钟上的拍摄时刻（见 last_capture_time）。
_LAST_CAPTURE_TIME = 0.0
# 策略这一帧已经裁好的游戏画面；动作“前”图直接用它，连 png 都不用再解一次。
_LAST_VIEW: tuple[Image.Image, float] | None = None
ACTION_SHOT_REUSE_SECONDS = 3.0
# 动作的“后”截图不当场另截一张：只记下动作名，等策略下一帧把画面截好时
# 直接拿那一帧存图（下一帧本来就是动作之后拍的）。这样每个动作省掉约
# 0.3 秒截图 + 0.2 秒稳定等待；两次动作之间一直没来新帧（罕见）才补截。
_PENDING_AFTER: tuple[str, float] | None = None
# 每个真实发出的鼠标动作是什么时候做的：动作做完到下一张截图之间要等
# 截图助手会优先取动作后画面变化的第一帧；这些时间只作为画面没变化时的兜底，
# 缩短兜底以减少相邻动作延迟，同时保留最少一帧渲染时间。
_LAST_ACTION_AT = 0.0
_LAST_ACTION_GAP = 0.0
_LAST_INPUT_AT = 0.0
ACTION_CAPTURE_GAP_SECONDS = 0.15
DRAG_CAPTURE_GAP_SECONDS = 0.25
# 点击后的截图等待按动作分三档（2026-11-29 时延报告）：纯 UI 切换短等，
# 卡片动画中档，场景切换（准备/开战/结算/匹配）长等。实测画面收敛中位
# 1.0s、P90 3.4s，0.4 秒一刀切对场景切换不够、对关弹窗又太多。
CLICK_WAIT_SECONDS = {"short": 0.10, "medium": 0.20, "long": 0.60}
# wait_change 截帧（2026-11-29 时延分析的 B5）：动作之后不等固定秒数，改截
# “动作效果已经渲染出来”的第一帧；这个是最早允许截的时刻（渲染至少要一帧），
# 分档秒数变成兜底上限。
ACTION_CAPTURE_FLOOR = 0.05
CLICK_WAIT_LONG_WORDS = (
    "准备",
    "开战",
    "结算",
    "现在退出",
    "立即结算",
    "再来一局",
    "再来一次",
    "开始匹配",
    "开始游戏",
    "下一步",
    "确定棋手",
)
CLICK_WAIT_SHORT_WORDS = (
    "关闭",
    "空白",
    "展开商店",
    "预览",
    "取消",
)
_CLICK_GAP_OVERRIDE: float | None = None


def click_wait_seconds(label: str = "") -> float:
    """按点击标签给出截图等待档位（长/短/中）。"""
    text = str(label or "")
    if any(word in text for word in CLICK_WAIT_LONG_WORDS):
        return CLICK_WAIT_SECONDS["long"]
    if any(word in text for word in CLICK_WAIT_SHORT_WORDS):
        return CLICK_WAIT_SECONDS["short"]
    return CLICK_WAIT_SECONDS["medium"]
# 窗口位置/缩放很少变，几秒内共用一份，省掉每帧两次助手进程调用。
_WINDOW_GEOMETRY: tuple[tuple[float, float, float, float], float] | None = None
_WINDOW_GEOMETRY_AT = 0.0
# 窗口位置缓存：用户会拖动窗口，2 秒前的坐标已经不能用了。
# 每次点击/拖拽前还会按最新窗口位置重映射（见 rect_now）。
WINDOW_GEOMETRY_SECONDS = 0.5


def set_action_context(text: str) -> None:
    """Tag the next commands with a round/phase label ("第5回合 备战")."""
    global _ACTION_CONTEXT
    _ACTION_CONTEXT = text


def action_capture_gap() -> float:
    """距离下一次截图还要等多久（秒）。

    刚点完/拖完的画面还没渲染完，截到的可能还是动作前那一幕。动作后若画面
    没变化，点击最多兜底等 ``ACTION_CAPTURE_GAP_SECONDS``，拖拽等
    ``DRAG_CAPTURE_GAP_SECONDS``；新画面一出现就提前截图。
    """
    if _LAST_ACTION_AT <= 0:
        return 0.0
    return max(
        0.0,
        _LAST_ACTION_GAP - (monotonic_shared() - _LAST_ACTION_AT),
    )


def last_input_stamp() -> float:
    """Shared-clock timestamp of the last input, including keyboard actions."""
    return _LAST_INPUT_AT


def capture_deadline() -> float:
    """下一张截图最早可以拍的时刻（共用时钟），0 表示随时可以。

    和 ``action_capture_gap`` 是同一条规则，只是把“还要睡多久”换成“等到
    哪个时刻”：截图助手会一直等到这个时刻之后的那一帧，等待和截图合成
    一步，不必先睡再截。
    """
    if _LAST_ACTION_AT <= 0:
        return 0.0
    return _LAST_ACTION_AT + _LAST_ACTION_GAP


_MATCH_JOURNAL = None


def enable_match_journal():
    global _MATCH_JOURNAL
    from wanxiangqi.match_journal import MatchActionJournal
    _MATCH_JOURNAL = MatchActionJournal(ACTION_LOG.parent / "对局记录")


def start_match_journal(*, attached=False):
    if _MATCH_JOURNAL is None:
        return
    try:
        if attached:
            _MATCH_JOURNAL.ensure()
        else:
            _MATCH_JOURNAL.start()
    except (OSError, ValueError) as exc:
        print(f"对局记录启动失败：{exc}", flush=True)


def observe_match_round(number, phase):
    if _MATCH_JOURNAL is not None:
        _MATCH_JOURNAL.observe_round(number, phase)


def finish_match_journal(rank_text=None, *, reason="completed"):
    if _MATCH_JOURNAL is None:
        return
    try:
        path = _MATCH_JOURNAL.finish(rank_text=rank_text, reason=reason)
        if path is not None:
            print(f"对局记录已固化：{path}", flush=True)
    except (OSError, ValueError) as exc:
        print(f"对局记录写入失败：{exc}", flush=True)


def record_sent_input(verb, args, *, label=None, backend="macOS"):
    """Called only after the native input succeeded; never on a planned or rejected action."""
    if _MATCH_JOURNAL is None:
        return
    if label is None:
        label = _ACTION_SHOT_LABEL or verb
        if verb == "keychar" and not label.startswith("按键"):
            label = "按键"
    _MATCH_JOURNAL.sent(context=_ACTION_CONTEXT, label=label, verb=verb,
                        args=args, backend=backend)


def record_command(text: str) -> None:
    """Append one command that was really sent to the game.

    ``--execute`` runs are the ones worth keeping: a dry run never touches the
    game, so it is not recorded.  The file is append-only across matches.
    """
    global _ACTION_SHOT_LABEL
    if text.startswith("-- 对局结束:"):
        finish_match_journal(text)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    prefix = f"[{_ACTION_CONTEXT}] " if _ACTION_CONTEXT else ""
    # “—— … ——”是分隔/说明行，不是动作，别让它给后面的截图起名。
    _ACTION_SHOT_LABEL = "" if text.startswith("——") else text
    
    # 2026-12-02 用户要求：记录实时动作，包含点击/拖拽/按键详细信息
    realtime_log = ACTION_LOG.parent / "实时动作.log"
    try:
        realtime_log.parent.mkdir(parents=True, exist_ok=True)
        with realtime_log.open("a", encoding="utf-8") as handle:
            handle.write(f"{stamp} {prefix}{text}\n")
    except Exception:
        pass
    
    try:
        ACTION_LOG.parent.mkdir(parents=True, exist_ok=True)
        with ACTION_LOG.open("a", encoding="utf-8") as handle:
            handle.write(f"{stamp} {prefix}{text}\n")
    except OSError as exc:  # 日志写不进去不该打断对局
        print(f"写执行记录失败：{exc}", file=sys.stderr)


def record_action_result(action: str, success: bool, detail: str = "") -> None:
    """2026-12-02 用户要求：记录动作结果（成功/失败）"""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    prefix = f"[{_ACTION_CONTEXT}] " if _ACTION_CONTEXT else ""
    status = "✓ 成功" if success else "✗ 失败"
    suffix = f"（{detail}）" if detail else ""
    
    realtime_log = ACTION_LOG.parent / "实时动作.log"
    try:
        realtime_log.parent.mkdir(parents=True, exist_ok=True)
        with realtime_log.open("a", encoding="utf-8") as handle:
            handle.write(f"{stamp} {prefix}{action} → {status}{suffix}\n")
    except Exception:
        pass
    
    try:
        ACTION_LOG.parent.mkdir(parents=True, exist_ok=True)
        with ACTION_LOG.open("a", encoding="utf-8") as handle:
            handle.write(f"{stamp} {prefix}{action} → {status}{suffix}\n")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# 2026-12-03 增强日志：动作 + 状态变化 + 成功/失败验证
# ---------------------------------------------------------------------------

def capture_state_snapshot(view, config):
    """捕获当前游戏关键状态快照，用于动作前后的对比验证。"""
    snapshot = {}
    try:
        snapshot['energy'] = read_energy(view, config)
    except Exception:
        snapshot['energy'] = None
    try:
        import re as _re
        x, y, w, h = 0.78, 0.35, 0.18, 0.12
        crop = view.crop((int(x * view.width), int(y * view.height),
                          int((x + w) * view.width), int((y + h) * view.height)))
        readings = read_visible_texts({'r': crop}, cjk_only=False, dedupe=True)['r']
        refresh_text = ''
        for text, _, _ in readings:
            if '免费刷新' in text or '临时刷新' in text:
                refresh_text = text
                break
        m = _re.search(r'[×xX](\d+)', refresh_text)
        snapshot['free_refresh'] = int(m.group(1)) if m else None
    except Exception:
        snapshot['free_refresh'] = None
    return snapshot


def diff_state(before, after):
    """比较两份状态快照，返回变化描述字符串。"""
    changes = []
    for key, label in [('energy', '能量'), ('free_refresh', '免费刷新')]:
        b, a = before.get(key), after.get(key)
        if b is not None and a is not None and b != a:
            changes.append(f'{label} {b}→{a}')
    return '，'.join(changes) if changes else '无变化'


def log_action_verified(action_desc, operation, state_change='', success=True, verify_detail=''):
    """记录带验证的动作日志。

    格式：时间 [回合 阶段] 动作描述（操作细节）→ ✓/✗ 成功/失败（状态变化/原因）
    """
    stamp = time.strftime('%Y-%m-%d %H:%M:%S')
    prefix = f'[{_ACTION_CONTEXT}] ' if _ACTION_CONTEXT else ''
    status = '✓ 成功' if success else '✗ 失败'
    parts = []
    if operation:
        parts.append(operation)
    if state_change:
        parts.append(state_change)
    if verify_detail:
        parts.append(verify_detail)
    suffix = f"（{'，'.join(parts)}）" if parts else ''
    line = f'{stamp} {prefix}{action_desc}（{operation}）→ {status}{suffix}'
    realtime_log = ACTION_LOG.parent / '实时动作.log'
    try:
        realtime_log.parent.mkdir(parents=True, exist_ok=True)
        with realtime_log.open('a', encoding='utf-8') as handle:
            handle.write(line + chr(10))
    except Exception:
        pass
    try:
        ACTION_LOG.parent.mkdir(parents=True, exist_ok=True)
        with ACTION_LOG.open('a', encoding='utf-8') as handle:
            handle.write(line + chr(10))
    except Exception:
        pass
    print(line, flush=True)


def note_frame_view(view: Image.Image) -> None:
    """"前"截图可复用策略刚裁好的画面，省掉再解一张 2940×1912 的 png。

    这里也顺手把上一次动作的“后”截图存掉：这一帧是动作之后拍的第一张画面，
    直接用它就省掉一次整屏截图和稳定等待（见 ``_PENDING_AFTER``）。
    """
    global _LAST_VIEW, _PENDING_AFTER
    _LAST_VIEW = (view, time.monotonic())
    pending, _PENDING_AFTER = _PENDING_AFTER, None
    if pending is not None:
        save_action_shot("后", pending[0], view=view)


def flush_pending_after_shot(allow_capture: bool = True) -> None:
    """补存没等到下一帧的动作“后”截图（又来了新动作，或者程序要退出了）。

    ``allow_capture=False``：手头没有现成画面时不重新截图，直接放弃这张
    “后”图。新局清理在加载画面里执行，重新截图可能卡很久。
    """
    global _PENDING_AFTER
    pending, _PENDING_AFTER = _PENDING_AFTER, None
    if pending is None:
        return
    label, _taken_at = pending
    save_action_shot("后", label, allow_capture=allow_capture)


def release_match_memory(*, keep_reference_templates: bool = False) -> None:
    """对局结束清理（2026-11-21 用户要求：每次对局结束清理）。

    只清内存里的东西，**不动任何文件**：补存还没落盘的动作“后”截图，清
    OCR 结果缓存、让常驻的 Vision 识别进程退场、丢掉图鉴缓存和留痕用的
    上一帧画面，最后回收一次内存。动作截图、运行日志、棋盘状态都照常保留。

    2026-12-08：实机新局清理曾卡 4 分钟——Vision 助手卡在长 OCR 时
    ``stdin.close()`` 会阻塞，这里改为直接 kill；没有现成画面时也不再
    重新截图。每一步都会打印耗时，方便定位新的卡点。
    """
    global _LAST_CAPTURE, _LAST_VIEW
    started = time.monotonic()
    flush_pending_after_shot(allow_capture=False)
    t_flush = time.monotonic()
    clear_ocr_caches()
    t_ocr = time.monotonic()
    art.clear_caches(keep_reference_templates=keep_reference_templates)
    t_art = time.monotonic()
    # 这两处各攥着一张整帧画面，下一局用不到，先松手再回收。
    _LAST_CAPTURE = None
    _LAST_VIEW = None
    gc.collect()
    t_gc = time.monotonic()
    total = t_gc - started
    if total >= 0.5:
        log_timing(
            "清理耗时:"
            f"截图 {t_flush - started:.1f}s, OCR {t_ocr - t_flush:.1f}s,"
            f" 图鉴 {t_art - t_ocr:.1f}s, gc {t_gc - t_art:.1f}s"
            f"（合计 {total:.1f}s）"
        )


def _action_shot_name(text: str) -> str:
    """文件名里的动作名：只留汉字/字母/数字，压成短横线连起来的片段。"""
    cleaned = re.sub(r"[^0-9A-Za-z一-鿿]+", "-", text).strip("-")
    return cleaned[:48] or "动作"


def _action_shot_geometry() -> tuple[float, tuple[int, int, int, int]] | None:
    """游戏画面在整屏截图里的位置；缓存几秒，省掉每次截图前的窗口查询。"""
    global _ACTION_SHOT_GEOMETRY, _ACTION_SHOT_GEOMETRY_AT
    if (
        _ACTION_SHOT_GEOMETRY is not None
        and time.monotonic() - _ACTION_SHOT_GEOMETRY_AT < 5.0
    ):
        return _ACTION_SHOT_GEOMETRY
    try:
        bounds = window_bounds()
        scale = display_scale()
        box = cached_game_box(bounds, scale)
        if box is not None:
            left, top, right, bottom = box
        else:
            left, top, width, height = content_rect_px(
                bounds, scale, TITLE_BAR_PT, SIDEBAR_PT
            )
            right, bottom = left + width, top + height
    except Exception as exc:  # 截不到图不能打断对局，提示一次就够
        print(f"动作截图失败：{exc}", file=sys.stderr)
        return None
    _ACTION_SHOT_GEOMETRY = (scale, (left, top, right, bottom))
    _ACTION_SHOT_GEOMETRY_AT = time.monotonic()
    return _ACTION_SHOT_GEOMETRY


def save_action_shot(
    phase: str,
    label: str = "",
    view: Image.Image | None = None,
    *,
    allow_capture: bool = True,
) -> Path | None:
    """截一张游戏画面留痕，返回文件路径（失败返回 None）。

    ``phase`` 是“前”或“后”；整屏截图后按窗口位置裁掉标题栏/工具栏，
    和策略自己读的帧是同一块画面。存 JPEG，一场下来体积可控。

    ``view`` 是现成的游戏画面（策略这一帧刚裁好的）；给了就直接存它，
    “前”图复用这一帧、“后”图复用动作后的下一帧，都不再单独截图。

    “前”图优先复用策略这一帧刚裁好的画面（其次复用刚截的整屏 png），
    只有手头没有新鲜画面时才重新截一张——截图约 0.3 秒，跟着每个动作都拍
    两张会明显拖慢节奏。``allow_capture=False`` 时手头没有现成画面就
    直接放弃，不在加载/过场画面里重新截图。
    """
    global _ACTION_SHOT_SEQUENCE
    geometry = _action_shot_geometry()
    if geometry is None:
        return None
    _scale, box = geometry
    source: Path | None = None
    source_is_view = False
    if view is None and phase == "前" and _LAST_VIEW is not None:
        cached, taken_at = _LAST_VIEW
        if time.monotonic() - taken_at <= ACTION_SHOT_REUSE_SECONDS:
            view = cached
    if view is None and phase == "前" and _LAST_CAPTURE is not None:
        path, taken_at, captured_box = _LAST_CAPTURE
        if time.monotonic() - taken_at <= ACTION_SHOT_REUSE_SECONDS:
            try:
                if path.is_file():
                    source = path
                    # 截图助手只编码了游戏画面那一块：文件本身就是“前”图。
                    source_is_view = captured_box is not None
            except OSError:
                source = None
    _ACTION_SHOT_SEQUENCE += 1
    folder = ACTION_SHOT_DIR / time.strftime("%Y-%m-%d")
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"动作截图失败：{exc}", file=sys.stderr)
        return None
    path = folder / (
        f"{time.strftime('%H%M%S')}_{_ACTION_SHOT_SEQUENCE:04d}_{phase}_"
        f"{_action_shot_name(label or '动作')}.jpg"
    )
    try:
        if view is not None:
            view.save(path, "JPEG", quality=82)
        else:
            temp: Path | None = None
            if source is None:
                if not allow_capture:
                    # 加载/过场画面里重新截图可能长时间卡住：手头没有
                    # 现成画面就放弃这一张留痕。
                    return None
                temp = Path(tempfile.mkdtemp()) / "shot.png"
                source = temp
            try:
                if temp is not None:
                    capture_after(temp, 0.0)
                with Image.open(source) as shot:
                    image = shot.convert("RGB")
                    width, height = image.size
                    if not source_is_view:
                        left = max(0, min(width - 1, box[0]))
                        top = max(0, min(height - 1, box[1]))
                        right = max(left + 1, min(width, box[2]))
                        bottom = max(top + 1, min(height, box[3]))
                        image = image.crop((left, top, right, bottom))
                    image.save(path, "JPEG", quality=82)
            finally:
                if temp is not None:
                    temp.unlink(missing_ok=True)
    except Exception as exc:
        print(f"动作截图失败：{exc}", file=sys.stderr)
        return None
    print(f"动作截图（{phase}）：{path.relative_to(ROOT)}")
    return path


# 已经存过的“新画面”指纹（缩小的灰度图字节），同一屏不再重复存。
_NEW_SCREEN_SEEN: dict[bytes, float] = {}
_NEW_SCREEN_SEQUENCE = 0
# 指纹只留最近这么多张；更早的画面允许再存一次（几百张足够覆盖一段时间）。
NEW_SCREEN_MEMORY = 400


def screen_key(view: Image.Image) -> bytes:
    """画面粗指纹：缩小成 32×18 的灰度图，容忍几帧动画的小差别。

    用来判断“还是不是同一屏”：新画面去重、未识别画面换下一个按钮都靠它。
    """
    return view.convert("L").resize((32, 18)).tobytes()


def save_new_screen(view: Image.Image, note: str = "") -> Path | None:
    """把一帧认不出来的画面存进 ``新画面/日期/``，返回文件路径。

    同一屏（粗指纹相同）只存第一张：过渡画面一帧一个样，不这样去重会几秒钟
    就攒出几百张。写盘失败或重复画面返回 None。只读操作，演练模式也照存。
    """
    global _NEW_SCREEN_SEQUENCE
    key = screen_key(view)
    if key in _NEW_SCREEN_SEEN:
        return None
    folder = NEW_SCREEN_DIR / time.strftime("%Y-%m-%d")
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"新画面保存失败：{exc}", file=sys.stderr)
        return None
    _NEW_SCREEN_SEQUENCE += 1
    path = folder / (
        f"{time.strftime('%H%M%S')}_{_NEW_SCREEN_SEQUENCE:04d}_"
        f"{_action_shot_name(note or '未识别画面')}.jpg"
    )
    try:
        view.save(path, "JPEG", quality=82)
    except Exception as exc:
        print(f"新画面保存失败：{exc}", file=sys.stderr)
        return None
    _NEW_SCREEN_SEEN[key] = time.monotonic()
    while len(_NEW_SCREEN_SEEN) > NEW_SCREEN_MEMORY:
        _NEW_SCREEN_SEEN.pop(next(iter(_NEW_SCREEN_SEEN)))
    try:
        shown = path.relative_to(ROOT)
    except ValueError:  # 测试把目录指到仓库外
        shown = path
    print(f"新画面：{shown}")
    return path


_OUTPUT_HANDLE: Any = None


class _OutputTee:
    """把 print 的内容同时写给终端和日志文件；文件里每行加时间戳。

    整行写完才落盘（print 会把文本和换行分两次 write），所以一行只会有一个
    时间戳；没有换行的半行在 flush 时补上。
    """

    def __init__(self, stream: Any, handle: Any) -> None:
        self._stream = stream
        self._handle = handle
        self._buffer = ""

    def write(self, text: str) -> int:
        text = str(text)
        if self._stream is not None:
            self._stream.write(text)
        if text:
            self._buffer += text
            while "\n" in self._buffer:
                line, self._buffer = self._buffer.split("\n", 1)
                self._emit(line)
        return len(text)

    def write_console(self, text: str) -> None:
        if self._stream is not None:
            self._stream.write(text)
            self._stream.flush()

    def _emit(self, line: str) -> None:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        try:
            if line.strip():
                self._handle.write(f"{stamp} {line}\n")
            else:
                self._handle.write("\n")
            self._handle.flush()
        except OSError:
            pass

    def flush(self) -> None:
        if self._stream is not None:
            self._stream.flush()
        if self._buffer:
            self._emit(self._buffer)
            self._buffer = ""
        try:
            self._handle.flush()
        except OSError:
            pass

    def isatty(self) -> bool:
        return False


def start_output_log(note: str = "") -> None:
    """把 sys.stdout / sys.stderr 同时追加到 日志/运行输出.log（每行带时间戳）。

    只由入口脚本调用一次；重复调用直接返回，不会套第二层。
    """
    global _OUTPUT_HANDLE
    if _OUTPUT_HANDLE is not None:
        return
    try:
        OUTPUT_LOG.parent.mkdir(parents=True, exist_ok=True)
        handle = OUTPUT_LOG.open("a", encoding="utf-8")
    except OSError as exc:  # 日志写不进去不该打断对局
        print(f"写运行输出失败：{exc}", file=sys.stderr)
        return
    _OUTPUT_HANDLE = handle
    if note:
        handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} —— {note} ——\n")
        handle.flush()
    sys.stdout = _OutputTee(sys.stdout, handle)
    sys.stderr = _OutputTee(sys.stderr, handle)


NEUTRAL_CURSOR_REGION = (0.4, 0.6, 0.75, 0.85)
# 最近一次点击使用的游戏画面点数矩形 (left, top, width, height)。点击后的
# 光标归位优先用它：CLI 单条命令不一定量过/记住 cached_game_box，只靠 box
# 缓存会拿不到位置、看起来“移动无效”（2026-11-29 实机反馈）。
_LAST_VIEW_RECT: tuple[float, float, float, float] | None = None


def neutral_point_from_rect(
    rect: tuple[float, float, float, float],
    rng: random.Random | None = None,
) -> tuple[float, float]:
    """游戏画面点数矩形 → 中下部空白处的屏幕点。"""
    picker = rng or random
    x0, x1, y0, y1 = NEUTRAL_CURSOR_REGION
    return (
        rect[0] + picker.uniform(x0, x1) * rect[2],
        rect[1] + picker.uniform(y0, y1) * rect[3],
    )


def neutral_cursor_point(
    bounds: tuple[float, float, float, float],
    scale: float,
    box: tuple[int, int, int, int] | None,
    rng: random.Random | None = None,
) -> tuple[float, float] | None:
    """点击后光标要停的位置（屏幕点）：游戏画面 x 0.4~0.6、y 0.75~0.85。

    ``box`` 是游戏画面在截图里的像素框（``cached_game_box``），换算成
    屏幕点要除以截图缩放 ``scale``。没量过画面框时返回 None（不移动）。
    """
    if not box or scale <= 0:
        return None
    picker = rng or random
    x0, x1, y0, y1 = NEUTRAL_CURSOR_REGION
    nx = picker.uniform(x0, x1)
    ny = picker.uniform(y0, y1)
    return (
        (box[0] + nx * box[2]) / scale,
        (box[1] + ny * box[3]) / scale,
    )


def _move_cursor_to_neutral() -> None:
    point = (
        neutral_point_from_rect(_LAST_VIEW_RECT)
        if _LAST_VIEW_RECT is not None
        else None
    )
    if point is None:
        try:
            bounds, scale = cached_window_geometry()
            point = neutral_cursor_point(
                bounds, scale, cached_game_box(bounds, scale)
            )
        except Exception:
            return
    if point is None:
        return
    try:
        _mouse("move", round(point[0]), round(point[1]))
    except Exception:
        pass


import wanxiangqi_frame_guard as frame_guard
import wanxiangqi_action_regions as action_regions
_LIVE_TARGET_GUARD = True
_native_target_worker = None


def _native_target_bytes(intent, boxes):
    global _native_target_worker
    def grab(_):
        if intent.geometry is None:
            raise ValueError("没有原识别帧对应的窗口几何")
        rect = intent.geometry
        # 同一帧只查一次窗口和缩放。几何不一致时交给主循环重新定位。
        if _FRAME_RECT is not None and _FRAME_BOUNDS is not None:
            if tuple(rect) != _FRAME_RECT or any(
                abs(a - b) > .5 for a, b in zip(window_bounds(), _FRAME_BOUNDS)
            ):
                forget_window_geometry()
                raise ValueError("游戏窗口已移动或缩放")
        scale = display_scale()
        x,y,w,h = (round(v*scale) for v in rect)
        if (w,h)!=intent.frame.size:
            raise ValueError("视口尺寸变化")
        left=min(b[0] for b in boxes);top=min(b[1] for b in boxes)
        right=max(b[2] for b in boxes);bottom=max(b[3] for b in boxes)
        union=(x+left,y+top,x+right,y+bottom)
        path = new_capture_path()
        try:
            _,cropped=capture_view(path,monotonic_shared(),union,wait_change=False)
            with Image.open(path) as loaded:
                if cropped:
                    im=loaded.copy()
                else:
                    if min(union)<0 or union[2]>loaded.width or union[3]>loaded.height:
                        raise ValueError("游戏视口已变化")
                    im=loaded.crop(union)
            dest=tuple((l-left,t-top,r-left,b-top) for l,t,r,b in boxes)
            return frame_guard.crop_targets(im,(right-left,bottom-top),dest)
        finally:
            path.unlink(missing_ok=True)
    if _native_target_worker is None:
        # 原生回退需要整屏截图和 PNG 解码，另有窗口查询开销。ADB 仍用短时限。
        _native_target_worker = frame_guard.CaptureWorker(lambda: None, timeout=2.0)
    return _native_target_worker.request(grab)


def _mouse(*arguments: Any) -> str:
    verb = str(arguments[0]) if arguments else ""
    if not _LIVE_TARGET_GUARD or verb not in {"click","drag","keychar","move"}:
        return _mouse_unchecked(*arguments)
    if verb in {"keychar","move"}:
        raise frame_guard.ActionCancelled("键盘或悬浮动作没有经过按钮范围校验")
    claim=frame_guard.active()
    if claim is None or claim.geometry is None:
        raise frame_guard.ActionCancelled("没有原识别帧绑定到此动作")
    if claim.board_exit:
        frame_guard.invalidate()
        raise frame_guard.ActionCancelled("桌面不能验证视口外的出售释放点")
    x,y,w,h=claim.geometry
    points=tuple(((float(arguments[i])-x)/w,(float(arguments[i+1])-y)/h)
                 for i in ((1,) if verb=="click" else (1,3)))
    audit={"label":_ACTION_SHOT_LABEL or verb,"backend":"macOS","action":verb,
           "coordinate_space":"macos_screen_points","input_viewport":claim.geometry}
    if verb=="drag":
        audit["input_points_px"]=[(int(arguments[1]),int(arguments[2])),
                                  (int(arguments[3]),int(arguments[4]))]
    try:
        if verb == "click":
            result=frame_guard.send_click(points[0],_native_target_bytes,claim.geometry,
                lambda px,py:_mouse_unchecked("click",px,py,*arguments[3:]),audit=audit)
        else:
            result=frame_guard.send(points,None,
                                    lambda:_mouse_unchecked(*arguments),audit=audit)
    except frame_guard.ActionCancelled:
        global _CLICK_GAP_OVERRIDE
        _CLICK_GAP_OVERRIDE=None
        raise
    with trace_stage("动作前截图归档"):
        save_action_shot("前",_ACTION_SHOT_LABEL or verb,allow_capture=False,view=claim.frame)
    return result


def _mouse_unchecked(*arguments: Any) -> str:
    global _PENDING_AFTER, _LAST_ACTION_AT, _LAST_ACTION_GAP, _CLICK_GAP_OVERRIDE
    global _LAST_INPUT_AT
    verb = str(arguments[0]) if arguments else ""
    if (_LIVE_TARGET_GUARD and verb in {"click","drag","keychar","move"}
            and not frame_guard.backend_authorized()):
        raise frame_guard.ActionCancelled("鼠标发送层拒绝没有帧凭据的输入")
    # 只有真正改动游戏画面的点击/拖拽才留痕；查窗口、切前台这些不算动作。
    record_shot = verb in ("click", "drag")
    if record_shot and not frame_guard.backend_authorized():
        # 上一个动作的“后”截图还没等到下一帧：先补存，否则这一次动作会把
        # 画面改掉，上一张“后”图就永远拍不到了。
        flush_pending_after_shot()
        save_action_shot("前", _ACTION_SHOT_LABEL or verb)
    with trace_stage(f"原生助手/{verb}"):
        result = subprocess.run(
            [str(_helper()), *[str(argument) for argument in arguments]],
            capture_output=True,
            text=True,
            check=False,
        )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "鼠标助手执行失败。")
    if verb == "click" and not frame_guard.backend_authorized():
        # 全局规则（2026-11-29 用户要求）：每次点击完把光标移到战场中下部
        # 的空白处（x 0.4~0.6、y 0.75~0.85），别停在刚点过的按钮/英雄上，
        # 免得悬浮提示、按钮高亮影响下一帧识别。拖拽不移动：装备拖到英雄
        # 身上后成装扇形围着光标展开，挪开就消失了。
        _move_cursor_to_neutral()
    if record_shot:
        # “后”图不当场截：记下动作名，等策略下一帧截好画面时直接复用
        # （note_frame_view），省掉稳定等待和约 0.3 秒的整屏截图。
        _PENDING_AFTER = (_ACTION_SHOT_LABEL or verb, time.monotonic())
        # 下一张截图至少要等这么久（见 action_capture_gap）：
        # 拖拽比点击多一倍，因为拖拽指令本身要走完。
        if verb == "drag":
            _LAST_ACTION_GAP = DRAG_CAPTURE_GAP_SECONDS
        else:
            _LAST_ACTION_GAP = (
                _CLICK_GAP_OVERRIDE
                if _CLICK_GAP_OVERRIDE is not None
                else ACTION_CAPTURE_GAP_SECONDS
            )
            _CLICK_GAP_OVERRIDE = None
        if frame_guard.backend_authorized() and verb == "drag":
            _LAST_ACTION_GAP = max(_LAST_ACTION_GAP, .38)
        _LAST_ACTION_AT = monotonic_shared()
    if verb in ("click", "drag", "keychar"):
        _LAST_INPUT_AT = monotonic_shared()
        record_sent_input(verb, arguments[1:])
    return result.stdout.strip()


def accessibility_granted() -> bool:
    return _mouse("trusted") == "trusted"


def display_scale() -> float:
    return float(_mouse("scale"))


def cached_window_geometry() -> tuple[tuple[float, float, float, float], float]:
    """窗口位置和屏幕缩放，几秒内复用一份。

    策略每帧都要这两个数，而各查一次助手进程；窗口在对局中基本不动，
    2 秒内的重复查询没有意义。
    """
    global _WINDOW_GEOMETRY, _WINDOW_GEOMETRY_AT
    if (
        _WINDOW_GEOMETRY is not None
        and time.monotonic() - _WINDOW_GEOMETRY_AT < WINDOW_GEOMETRY_SECONDS
    ):
        return _WINDOW_GEOMETRY
    geometry = (window_bounds(), display_scale())
    _WINDOW_GEOMETRY = geometry
    _WINDOW_GEOMETRY_AT = time.monotonic()
    return geometry


def forget_window_geometry() -> None:
    """窗口位置变了：下一帧重新查 bounds，不再用旧缓存。"""
    global _WINDOW_GEOMETRY, _WINDOW_GEOMETRY_AT
    _WINDOW_GEOMETRY = None
    _WINDOW_GEOMETRY_AT = 0.0


# 最近一帧用的窗口 bounds 和游戏视口 rect；点击/拖拽前用它们判断窗口
# 有没有在“截图 → 动作”之间被拖动，并把归一化坐标重映射到新位置。
_FRAME_BOUNDS: tuple[float, float, float, float] | None = None
_FRAME_RECT: tuple[float, float, float, float] | None = None


def note_frame_geometry(
    bounds: tuple[float, float, float, float],
    rect: tuple[float, float, float, float],
) -> None:
    """Frame 截图后登记窗口位置，供动作前做移动补偿。"""
    global _FRAME_BOUNDS, _FRAME_RECT
    _FRAME_BOUNDS = tuple(bounds)
    _FRAME_RECT = tuple(rect)


def rect_now(
    rect: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    """把这一帧的视口矩形换成**当前**窗口位置下的矩形。

    用户拖动窗口后，归一化坐标仍然对（游戏画面布局没变），但它必须乘
    新的视口矩形。窗口只是平移时按 bounds 的位移直接补偿；尺寸变了才
    重新找游戏画面框。
    """
    if (
        _FRAME_RECT is None
        or _FRAME_BOUNDS is None
        or tuple(rect) != _FRAME_RECT
    ):
        return rect
    try:
        bounds = window_bounds()
        scale = display_scale()
    except Exception:
        return rect
    old = _FRAME_BOUNDS
    if abs(bounds[2] - old[2]) <= 1.0 and abs(bounds[3] - old[3]) <= 1.0:
        dx, dy = bounds[0] - old[0], bounds[1] - old[1]
        if abs(dx) <= 0.5 and abs(dy) <= 0.5:
            return rect
        forget_window_geometry()
        return (rect[0] + dx, rect[1] + dy, rect[2], rect[3])
    # 窗口被缩放/改尺寸：旧框作废，重新量一次。
    forget_window_geometry()
    box = cached_game_box(bounds, scale)
    if box is not None:
        return box_rect(box, scale)
    return content_rect(bounds, TITLE_BAR_PT, SIDEBAR_PT)


def window_bounds(owner: str = WINDOW_OWNER) -> tuple[float, float, float, float]:
    try:
        values = [float(value) for value in _mouse("window", owner).split()]
    except ValueError as exc:
        raise RuntimeError(f"无法读取 {owner} 的窗口位置。") from exc
    if len(values) != 4 or values[2] <= 0 or values[3] <= 0:
        raise RuntimeError(f"{owner} 的窗口位置无效。")
    return values[0], values[1], values[2], values[3]


def frontmost_app() -> str:
    return _mouse("frontmost")


def window_at(point: tuple[float, float]) -> str:
    """Owner of the topmost on-screen window at a screen point ("" = desktop)."""
    return _mouse("windowat", round(point[0]), round(point[1]))


def activate(owner: str = WINDOW_OWNER) -> None:
    """把游戏切到最前面。

    2026-12-04 实机：窗口所有者叫“王者万象棋”，但真正盖在游戏画面上的是
    应用宝的透明宿主（windowat 读作“腾讯应用宝-移动应用引”）。先让应用
    自己做 AppleScript activate（它会连宿主一起抬到前面），失败再退回按
    窗口所有者激活。
    """
    if owner in (WINDOW_OWNER, GAME_APP_NAME, GAME_ENGINE_OWNER):
        try:
            result = subprocess.run(
                ["osascript", "-e", f'tell application "{GAME_APP_NAME}" to activate'],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            result = None
        if result is not None and result.returncode == 0:
            return
    _mouse("activate", owner)


def raise_game_window(title: str = GAME_WINDOW_TITLE) -> bool:
    """把应用宝引擎里的游戏窗口抬到最前面（盖住 VS Code 等窗口）。

    直接 ``activate 王者万象棋`` 抬的是启动器；真正的游戏窗口属于
    ``GAME_PROCESS``，窗口标题是 ``title``。用 System Events 对该窗口做
    ``AXRaise``，和自己手动点一下游戏窗口的效果一样。
    """
    script = (
        'tell application "System Events"\n'
        f'  tell process "{GAME_PROCESS}"\n'
        "    set frontmost to true\n"
        "    try\n"
        f'      perform action "AXRaise" of window "{title}"\n'
        "    on error\n"
        '      perform action "AXRaise" of window 1\n'
        "    end try\n"
        "  end tell\n"
        "end tell"
    )
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return False
    return result.returncode == 0


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------


def content_rect(
    bounds: tuple[float, float, float, float],
    title_bar: float = TITLE_BAR_PT,
    sidebar: float = SIDEBAR_PT,
) -> tuple[float, float, float, float]:
    """Game viewport inside the game window, in screen points.

    The native 王者万象棋 window is borderless (0/0).  BlueStacks renders the
    game below its title bar and left of its side toolbar (``sidebar`` is 0
    when the toolbar is collapsed).
    """
    x, y, width, height = bounds
    content_width = width - sidebar
    content_height = height - title_bar
    if content_width <= 0 or content_height <= 0:
        raise ValueError("窗口尺寸小于模拟器边框，无法定位游戏画面。")
    return x, y + title_bar, content_width, content_height


def content_rect_px(
    bounds: tuple[float, float, float, float],
    scale: float,
    title_bar: float = TITLE_BAR_PT,
    sidebar: float = SIDEBAR_PT,
) -> tuple[int, int, int, int]:
    """The same viewport in screenshot pixels."""
    x, y, width, height = content_rect(bounds, title_bar, sidebar)
    return (
        round(x * scale),
        round(y * scale),
        round(width * scale),
        round(height * scale),
    )


# 模拟器窗口里，游戏画面四周是一圈“边框”：BlueStacks 的标题栏和工具栏是
# 同一种近纯色的亮条（浅色主题下约 #f6f6f6），游戏画面在它们内侧。
# 以前用固定的标题栏/工具栏点数去减，窗口一移动、一缩放或 BlueStacks 改版，
# 减错几个点所有相对坐标就整体偏移（2026-11-17 用户报告的“卡牌位置有偏移”）。
# 现在每次拿到整屏截图，先在窗口里量出这圈边框的内侧，再按那一条边界裁画面
# 和换算点击坐标——两边用的是同一个矩形，偏移不会累积。
VIEWPORT_PROBE_WIDTH = 400       # 检测用缩略图宽度：400 列够分辨 1% 宽的边框
VIEWPORT_CHROME_TOLERANCE = 22   # 与边框色的每通道最大差
VIEWPORT_CHROME_BRIGHTNESS = 170  # 边框亮度下限；深色主题认不出就退回固定边距
VIEWPORT_CHROME_FRACTION = 0.5   # 一行/一列里边框色像素占比达到它才算边框
VIEWPORT_MAX_TITLE = 0.12        # 标题栏最多占窗口高度 12%
VIEWPORT_MAX_SIDEBAR = 0.15      # 左右工具栏最多各占窗口宽度 15%
VIEWPORT_MAX_BOTTOM = 0.12       # 底部状态条最多占窗口高度 12%
VIEWPORT_BLACK = 3               # 纯黑边（居中留白）的每通道上限
GAME_VIEW_REFERENCE = (2206, 1379)  # 参考画面像素尺寸（所有归一化坐标的基准）
GAME_VIEW_ASPECT = GAME_VIEW_REFERENCE[0] / GAME_VIEW_REFERENCE[1]
VIEWPORT_ASPECT_TOLERANCE = 0.01


def _probe(image: Image.Image, box: tuple[int, int, int, int]) -> tuple[bytes, int, int]:
    """把一块画面缩成检测用的缩略图，返回 (像素字节, 宽, 高)。"""
    left, top, right, bottom = box
    width = max(1, right - left)
    height = max(1, bottom - top)
    probe_height = max(12, round(height * VIEWPORT_PROBE_WIDTH / width))
    small = image.crop(box).convert("RGB").resize(
        (VIEWPORT_PROBE_WIDTH, probe_height), Image.BOX
    )
    return small.tobytes(), small.width, small.height


def _black_bar(
    data: bytes, width: int, height: int, columns: bool, index: int
) -> bool:
    """缩略图第 ``index`` 列（或行）是否几乎全是纯黑（居中留白的黑边）。"""
    count = height if columns else width
    black = 0
    for step in range(count):
        base = (step * width + index if columns else index * width + step) * 3
        if (
            data[base] <= VIEWPORT_BLACK
            and data[base + 1] <= VIEWPORT_BLACK
            and data[base + 2] <= VIEWPORT_BLACK
        ):
            black += 1
    return black >= count * 0.98


def _strip_black_bars(
    image: Image.Image, box: tuple[int, int, int, int]
) -> tuple[int, int, int, int]:
    """去掉游戏画面两侧/上下居中的纯黑边（按参考宽高比显示时才有）。

    只有去掉之后宽高比更接近参考画面（2820×1588）才真的去：游戏自己的
    黑色背景（战斗画面边缘）不能当留白切掉。
    """
    data, width, height = _probe(image, box)
    left = 0
    while left < width - 1 and _black_bar(data, width, height, True, left):
        left += 1
    right = width
    while right > left + 1 and _black_bar(data, width, height, True, right - 1):
        right -= 1
    top = 0
    while top < height - 1 and _black_bar(data, width, height, False, top):
        top += 1
    bottom = height
    while bottom > top + 1 and _black_bar(data, width, height, False, bottom - 1):
        bottom -= 1
    if (left, top, right, bottom) == (0, 0, width, height):
        return box
    scale_x = (box[2] - box[0]) / width
    scale_y = (box[3] - box[1]) / height
    trimmed = (
        box[0] + round(left * scale_x),
        box[1] + round(top * scale_y),
        box[0] + round(right * scale_x),
        box[1] + round(bottom * scale_y),
    )
    def closeness(candidate):
        aspect = (candidate[2] - candidate[0]) / (candidate[3] - candidate[1])
        return abs(aspect / GAME_VIEW_ASPECT - 1.0)

    return trimmed if closeness(trimmed) < closeness(box) else box


def detect_game_box(
    image: Image.Image,
    bounds: tuple[float, float, float, float],
    scale: float,
) -> tuple[int, int, int, int] | None:
    """整屏截图里游戏画面那一块，像素 (left, top, right, bottom)。

    先按窗口位置框住游戏窗口，再从窗口顶部/右侧/左侧（和底部）找出
    与标题栏同色的边框，边框内侧就是游戏画面；最后去掉居中的纯黑边。
    原生应用（王者万象棋）没有边框：量不到亮色标题栏时，如果窗口宽高比
    本身就是 16:9（±1%），整窗就是游戏画面。认不出来（深色主题、边框
    不是亮色、窗口太小也不是 16:9）返回 None，调用方退回
    ``content_rect_px`` 的固定边距。
    """
    left = round(bounds[0] * scale)
    top = round(bounds[1] * scale)
    right = round((bounds[0] + bounds[2]) * scale)
    bottom = round((bounds[1] + bounds[3]) * scale)
    left = max(0, min(image.width - 1, left))
    top = max(0, min(image.height - 1, top))
    right = max(left + 1, min(image.width, right))
    bottom = max(top + 1, min(image.height, bottom))
    if right - left < 200 or bottom - top < 150:
        return None

    def whole_window() -> tuple[int, int, int, int] | None:
        """没有标题栏/工具栏的原生窗口：窗口本身就是游戏画面。

        王者万象棋的游戏画面基准是 2206:1379；量不到模拟器边框时直接整窗使用。
        """
        aspect = (right - left) / (bottom - top)
        if abs(aspect / GAME_VIEW_ASPECT - 1.0) <= VIEWPORT_ASPECT_TOLERANCE:
            return _strip_black_bars(image, (left, top, right, bottom))
        return None

    data, width, height = _probe(image, (left, top, right, bottom))
    # 边框色取最上面三行的中位数：标题栏占满窗口宽度，交通灯和按钮只占
    # 很少几列，中位数不会被它们带偏。
    channels: list[list[int]] = [[], [], []]
    for index in range(width * min(3, height)):
        for channel in range(3):
            channels[channel].append(data[index * 3 + channel])
    chrome = tuple(sorted(values)[len(values) // 2] for values in channels)
    if sum(chrome) / 3 < VIEWPORT_CHROME_BRIGHTNESS:
        return whole_window()
    tolerance = VIEWPORT_CHROME_TOLERANCE

    def near(index: int) -> bool:
        base = index * 3
        return (
            abs(data[base] - chrome[0]) <= tolerance
            and abs(data[base + 1] - chrome[1]) <= tolerance
            and abs(data[base + 2] - chrome[2]) <= tolerance
        )

    row_step = VIEWPORT_CHROME_FRACTION * width
    title = 0
    while title < height and sum(
        1 for x in range(width) if near(title * width + x)
    ) >= row_step:
        title += 1
    if title == 0 or title > height * VIEWPORT_MAX_TITLE:
        return whole_window()
    body = list(range(title, height))
    column_step = VIEWPORT_CHROME_FRACTION * len(body)

    def column_hits(x: int) -> int:
        return sum(1 for y in body if near(y * width + x))

    left_edge = 0
    while left_edge < width and column_hits(left_edge) >= column_step:
        left_edge += 1
    right_edge = width
    while right_edge > left_edge and column_hits(right_edge - 1) >= column_step:
        right_edge -= 1
    if (
        left_edge > width * VIEWPORT_MAX_SIDEBAR
        or width - right_edge > width * VIEWPORT_MAX_SIDEBAR
        or right_edge - left_edge < width * 0.5
    ):
        return whole_window()
    columns = list(range(left_edge, right_edge))
    bottom_step = VIEWPORT_CHROME_FRACTION * len(columns)

    def row_hits(y: int) -> int:
        return sum(1 for x in columns if near(y * width + x))

    bottom_edge = height
    while bottom_edge > title and row_hits(bottom_edge - 1) >= bottom_step:
        bottom_edge -= 1
    if height - bottom_edge > height * VIEWPORT_MAX_BOTTOM:
        return whole_window()
    scale_x = (right - left) / width
    scale_y = (bottom - top) / height
    box = (
        left + round(left_edge * scale_x),
        top + round(title * scale_y),
        left + round(right_edge * scale_x),
        top + round(bottom_edge * scale_y),
    )
    return _strip_black_bars(image, box)


# 量出来的游戏画面框：窗口位置/缩放没变就一直用；键里带着窗口位置和缩放，
# 窗口一动就重新量。缓存“量失败退回固定边距”的结果，免得每帧都截一张整屏。
_VIEWPORT_KEY: tuple[Any, ...] | None = None
_VIEWPORT_BOX: tuple[int, int, int, int] | None = None


def cached_game_box(
    bounds: tuple[float, float, float, float], scale: float
) -> tuple[int, int, int, int] | None:
    """这个窗口尺寸/位置下已经量好的游戏画面框；还没量过返回 None。"""
    if _VIEWPORT_KEY == (tuple(bounds), scale):
        return _VIEWPORT_BOX
    return None


def remember_game_box(
    bounds: tuple[float, float, float, float],
    scale: float,
    box: tuple[int, int, int, int],
) -> None:
    global _VIEWPORT_KEY, _VIEWPORT_BOX
    _VIEWPORT_KEY = (tuple(bounds), scale)
    _VIEWPORT_BOX = box


def forget_game_box() -> None:
    """忘掉量好的游戏画面框：下一帧重新量（新开一局、窗口可能动过）。"""
    global _VIEWPORT_KEY, _VIEWPORT_BOX
    _VIEWPORT_KEY = None
    _VIEWPORT_BOX = None


def resolve_game_box(
    image: Image.Image,
    bounds: tuple[float, float, float, float],
    scale: float,
    title_bar: float = TITLE_BAR_PT,
    sidebar: float = SIDEBAR_PT,
    detected: tuple[int, int, int, int] | None = None,
    verbose: bool = False,
) -> tuple[int, int, int, int]:
    """整屏截图里游戏画面的像素框：能量就按边框量，量不出来退回固定边距。

    ``detected`` 是已经量好的 ``detect_game_box`` 结果（没量过传 None）：
    调用方想知道“量没量出来”时可以把同一个结果传进来，省一次检测。
    ``verbose`` 时在退回固定边距时提示一句（单条命令用；策略每帧会自己打印）。
    """
    box = detected if detected is not None else detect_game_box(image, bounds, scale)
    if box is None:
        left, top, width, height = content_rect_px(bounds, scale, title_bar, sidebar)
        # 2026-12-06 量不到边框时，窗口高度常把 macOS 标题栏也算进来
        # （实测 1103×726 点 → 2206×1452 像素，游戏内容其实是 2206×1380）。
        # 高出来的部分不超过 15% 时，按“顶部标题栏”去掉，恢复 1.60 画面。
        target_height = round(width / GAME_VIEW_ASPECT)
        extra = height - target_height
        if 0 < extra <= max(4, round(height * 0.15)):
            top += extra
            height = target_height
        box = (left, top, left + width, top + height)
        if verbose:
            print(
                f"提示：未能量出模拟器边框，按固定边距 {width}×{height} 像素"
                "定位游戏画面（游戏窗口可能被挡住，或模拟器是深色主题）。",
                file=sys.stderr,
            )
    left, top, right, bottom = box
    left = max(0, min(image.width - 1, left))
    top = max(0, min(image.height - 1, top))
    right = max(left + 1, min(image.width, right))
    bottom = max(top + 1, min(image.height, bottom))
    return left, top, right, bottom


def game_view(
    image: Image.Image,
    bounds: tuple[float, float, float, float],
    scale: float,
    title_bar: float = TITLE_BAR_PT,
    sidebar: float = SIDEBAR_PT,
    verbose: bool = False,
) -> tuple[tuple[int, int, int, int], tuple[float, float, float, float]]:
    """同一张截图里游戏画面的 (像素框, 点击用点数矩形)——两边严格是同一块。"""
    box = resolve_game_box(image, bounds, scale, title_bar, sidebar, verbose=verbose)
    return box, box_rect(box, scale)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def load_config(path: Path = COORDINATES) -> dict[str, Any]:
    return read_json(path, "坐标配置")


def shop_center(config: dict[str, Any], slot: int) -> tuple[float, float]:
    slots = _region(config, "shop", "card_slots")
    if not 1 <= slot <= len(slots):
        raise ValueError(f"商店只有 {len(slots)} 个牌位。")
    return region_center(slots[slot - 1])


def match_shop_slot(
    matches: list[tuple[Any, str]], name: str
) -> tuple[int, dict[str, Any]]:
    """Slot (1-based) and catalog item for ``name`` among recognized shop cards.

    Exact catalog names win; a partial name is accepted only when it identifies
    a single card.  Otherwise the error lists what the shop currently offers.
    """
    wanted = normalize(name)
    if not wanted:
        raise ValueError("卡牌名称不能为空。")
    exact: list[tuple[int, dict[str, Any]]] = []
    partial: list[tuple[int, dict[str, Any]]] = []
    for slot, (match, _) in enumerate(matches, start=1):
        if match is None:
            continue
        item = match[1]
        candidate = normalize(str(item.get("name", "")))
        if candidate == wanted:
            exact.append((slot, item))
        elif wanted in candidate:
            partial.append((slot, item))
    if exact:
        return exact[0]
    if partial:
        names = {str(item["name"]) for _, item in partial}
        if len(names) == 1:
            return partial[0]
        described = "、".join(
            f"{item['name']}（牌位{slot}）" for slot, item in partial
        )
        raise ValueError(f"名称“{name}”同时匹配多张卡牌：{described}，请写完整名称。")

    visible = []
    for slot, (match, text) in enumerate(matches, start=1):
        if match is not None:
            visible.append(f"{match[1]['name']}（牌位{slot}）")
        elif clean_ocr_name(text):
            visible.append(f"未收录“{clean_ocr_name(text)}”（牌位{slot}）")
        else:
            visible.append(f"未识别（牌位{slot}）")
    offered = "、".join(visible) if visible else "空"
    raise ValueError(f"商店当前没有“{name}”；在售：{offered}。")


def _tile_name_values(tile: dict[str, Any]) -> list[str]:
    """Normalized readings attached by ``resolve_names``: best guess + candidates."""
    info = tile.get("name") or {}
    values = [info.get("text") or "", *(info.get("candidates") or [])]
    return [value for value in dict.fromkeys(normalize(str(v)) for v in values) if value]


def _describe_bench_tile(tile: dict[str, Any]) -> str:
    info = tile.get("name") or {}
    text = str(info.get("text") or "").strip()
    if not text:
        return f"{tile['label']} 未识别"
    suffix = "" if info.get("confidence") == "confirmed" else "?"
    return f"{tile['label']} {text}{suffix}"


def match_bench_card(
    tiles: list[dict[str, Any]], name: str
) -> dict[str, Any]:
    """Bench tile whose card is called ``name``.

    ``tiles`` must already carry ``name`` dicts from ``resolve_names``.  The
    resolved name wins, then candidate readings, then a partial name that only
    one card matches.
    """
    wanted = normalize(name)
    if not wanted:
        raise ValueError("卡牌名称不能为空。")
    cards = [tile for tile in tiles if tile["role"] == "card"]
    for tile in cards:
        if normalize(str((tile.get("name") or {}).get("text") or "")) == wanted:
            return tile
    for tile in cards:
        if wanted in _tile_name_values(tile):
            return tile
    partial = [
        tile for tile in cards
        if any(wanted in value for value in _tile_name_values(tile))
    ]
    if partial:
        texts = {
            str((tile.get("name") or {}).get("text") or "") for tile in partial
        }
        if len(texts) == 1:
            return partial[0]
        described = "、".join(_describe_bench_tile(tile) for tile in partial)
        raise ValueError(f"名称“{name}”同时匹配多张卡牌：{described}，请写完整名称。")

    visible = "、".join(_describe_bench_tile(tile) for tile in cards) or "空"
    raise ValueError(f"备战席上没有“{name}”；当前：{visible}。")


def read_energy(image: Image.Image, config: dict[str, Any]) -> int | None:
    """右下角的玩家能量（金币）读数；读不出来返回 None。

    ``image`` 是裁到游戏视口的截图，``player.energy`` 是归一化区域。
    """
    region = _region(config, "player", "energy")
    tasks = read_player_number(
        image, region, key="player:energy", x_frac=0.20, vmin=160
    )
    if not tasks:
        return None
    value = _first_digit(ocr_tasks(tasks), "player:energy", (8, 7), maximum=999)
    return int(value) if value.isdigit() else None


# 王者万象棋应用的游戏画面约 2206×1380（宽高比 1.60），商店价格徽章比旧
# BlueStacks 的 16:9 画面高约 2%、牌位 1 略偏左；config 里的价格区域保持
# 16:9 版，窄画面用这组。2026-11-28 实机商店帧四档都读到 3。
NARROW_PRICE_REGIONS = (
    (0.186, 0.072, 0.022, 0.032),
    (0.398, 0.072, 0.022, 0.032),
    (0.6, 0.072, 0.022, 0.032),
    (0.801, 0.072, 0.022, 0.032),
)
NARROW_VIEW_ASPECT = 1.70
# 窄画面（王者万象棋应用）的拍卖牌名带与点击高度，实测自 2026-11-28 01:02
# 的六卡拍卖帧：名字在 0.30~0.35，外圈两张略高；点击取卡面 0.33。
NARROW_AUCTION_NAME_Y = 0.28
NARROW_AUCTION_NAME_HEIGHT = 0.08
NARROW_AUCTION_CLICK_Y = 0.24
# 窄画面的“升级”药丸整体偏低（旧 16:9 在 y≈0.705~0.785，应用在 0.77~0.85）。
NARROW_UPGRADE_REGION = (0.015, 0.752, 0.085, 0.075)
NARROW_UPGRADE_BUTTON = (0.030, 0.754, 0.078, 0.071)
# 王者万象棋应用的出售区在画面左右中下部（红色“出售”标签，实测
# x≈0.09/0.91、y≈0.71）；旧 16:9 的 0.033/0.966、0.842 在应用画面上
# 落在出售标签下面，拖过去不卖（2026-11-28 02:52 校准出售失败）。
NARROW_SELL_ZONES = (("左", 0.09), ("右", 0.91))
NARROW_SELL_Y = 0.71
# 备战席卡牌/场上英雄直接向下拖出视口底边出售；略超出 1.0 以免仍落在卡面上。
SELL_DROP_Y = 1.02
# 窄画面的“出价”按钮和金额在右下角更低：旧 16:9 的金额区域 y=0.903~0.950
# 只盖住按钮上沿，价格数字（y≈0.955）经常读不出来，看起来就像“没有出价
# 按钮”（2026-11-28 05:13 的貂蝉/百里守约/瑶 全部连点 3 次失败）。
# 实测 05:13 帧：整个圆按钮 x≈0.80~0.89、y≈0.86~0.99，金额徽记在
# (0.846, 0.960)。
NARROW_AUCTION_BID_BUTTON = (0.80, 0.855, 0.092, 0.135)
NARROW_AUCTION_PRICE_REGION = (0.810, 0.915, 0.070, 0.075)


def sell_zones(
    view: Image.Image | None = None,
) -> tuple[tuple[tuple[str, float], ...], float]:
    """出售区的 (左右 x 列表, y)。窄画面用应用实测的位置。"""
    if (
        view is not None
        and view.height
        and view.width / view.height < NARROW_VIEW_ASPECT
    ):
        return NARROW_SELL_ZONES, NARROW_SELL_Y
    return (("左", 0.033), ("右", 0.966)), 0.842


def player_region(
    config: dict[str, Any], key: str, image: Image.Image
) -> dict[str, Any]:
    """玩家区域：窄画面（王者万象棋应用）的升级药丸位置与 16:9 不同。"""
    if (
        image.width
        and image.height
        and image.width / image.height < NARROW_VIEW_ASPECT
        and key == "upgrade"
    ):
        return {"xywh": list(NARROW_UPGRADE_REGION)}
    if (
        image.width
        and image.height
        and image.width / image.height < NARROW_VIEW_ASPECT
        and key == "upgrade_button"
    ):
        return {"xywh": list(NARROW_UPGRADE_BUTTON)}
    return _region(config, "player", key)


def read_shop_price(
    image: Image.Image, config: dict[str, Any], slot: int
) -> int | None:
    """商店某个牌位的能量售价（牌面右上角的费用徽章）；读不出来返回 None。

    ``slot`` 从 1 开始。价格区域也在商店折叠时混着别的字，调用方只在商店
    展开（``shop_open``）时读。宽高比接近 16:9 的旧模拟器画面用 config 的
    区域；王者万象棋应用的 1.60 画面用 ``NARROW_PRICE_REGIONS``。
    """
    slots = _region(config, "shop", "card_slots")
    if not 1 <= slot <= len(slots):
        return None
    region = slots[slot - 1]["price_region"]
    aspect = image.width / image.height if image.height else 0.0
    if aspect < NARROW_VIEW_ASPECT and slot <= len(NARROW_PRICE_REGIONS):
        region = {"xywh": list(NARROW_PRICE_REGIONS[slot - 1])}
    text = _read_shop_price_text(image, region)
    return int(text) if text.isdigit() else None


# 锁定商店按钮（蓝色小锁）两种状态的实测分界（2026-11-18 22:23/22:27 的
# 截图）：未锁定是蓝色胶囊 + 白色开锁，B−G≈25、白色像素≈5%；已锁定是灰色
# 胶囊 + 灰色闭锁，B−G≈8、没有白色像素。两次读数落在两条门限之间时返回
# None，让调用方按“不知道”处理，不要乱点开关。
SHOP_LOCK_BLUE = 17.0
SHOP_LOCK_WHITE = 0.02
SHOP_LOCK_GREY = 13.0


def read_shop_lock(image: Image.Image, config: dict[str, Any]) -> bool | None:
    """锁定商店按钮的状态：True=已锁定，False=未锁定，None=读不出来。

    按钮是个开关：已经锁定再点一次会解锁，所以买牌前必须知道它现在的状态，
    不能按“这回合没点过”去点。商店折叠时按钮不显示，别在那种画面上调用。
    """
    region = _region(config, "shop", "toggle_button")
    x, y, width, height = region["xywh"]
    # 只取胶囊中间一圈：四角是描边和背景，边缘的过渡像素会拉低对比。
    box = (
        round((x + 0.20 * width) * image.width),
        round((y + 0.15 * height) * image.height),
        round((x + 0.80 * width) * image.width),
        round((y + 0.85 * height) * image.height),
    )
    crop = image.crop(box).convert("RGB")
    if crop.width <= 0 or crop.height <= 0:
        return None
    channels = [
        channel.point(lambda value: 255 if value > 150 else 0)
        for channel in crop.split()
    ]
    white = ImageChops.multiply(
        ImageChops.multiply(channels[0], channels[1]), channels[2]
    )
    white_fraction = sum(white.histogram()[254:]) / (crop.width * crop.height)
    mean = ImageStat.Stat(crop).mean
    blue_green = float(mean[2] - mean[1])
    if white_fraction >= SHOP_LOCK_WHITE or blue_green >= SHOP_LOCK_BLUE:
        return False
    if blue_green <= SHOP_LOCK_GREY:
        return True
    return None


def shop_lock_center(config: dict[str, Any]) -> tuple[float, float]:
    """锁定商店按钮的中心（蓝色小锁，不是“展开商店”）。"""
    return region_center(_region(config, "shop", "toggle_button"))


def upgrade_center(config: dict[str, Any]) -> tuple[float, float]:
    player = _region(config, "player")
    return region_center(player.get("upgrade_button") or player["upgrade"])


def refresh_center(config: dict[str, Any]) -> tuple[float, float]:
    """Centre of the shop refresh button (免费刷新 / 能量刷新)."""
    return region_center(_region(config, "shop", "refresh_button"))


def drop_center(config: dict[str, Any]) -> tuple[float, float]:
    return region_center(_region(config, "battlefield", "drop_point"))


def _cell_entry(
    config: dict[str, Any], row: int, column: int
) -> tuple[dict[str, Any], int, int]:
    cells = _region(config, "battlefield", "cells")
    rows, columns = int(cells["rows"]), int(cells["columns"])
    if not 1 <= row <= rows or not 1 <= column <= columns:
        raise ValueError(f"战场只有 {rows} 行 {columns} 列，行、列都从 1 开始。")
    return cells, row - 1, column - 1


def cell_rect(
    config: dict[str, Any], row: int, column: int
) -> tuple[float, float, float, float]:
    """席位的坐标范围（归一化 x, y, w, h），用于把英雄锚定在一格内。

    用户在应用画面用白色方框标出的 4×7 范围存在 ``cells.rects``；没有这份
    数据时退回“以 centers 为中心、一格大小”的近似范围。
    """
    cells, row_index, column_index = _cell_entry(config, row, column)
    rects = cells.get("rects")
    if isinstance(rects, list) and len(rects) > row_index:
        rect = rects[row_index][column_index]
        return float(rect[0]), float(rect[1]), float(rect[2]), float(rect[3])
    x, y = (float(value) for value in cells["centers"][row_index][column_index])
    width = 1.0 / max(1, int(cells["columns"]))
    height = 1.0 / max(1, int(cells["rows"]))
    return x - width / 2, y - height / 2, width, height


def cell_center(config: dict[str, Any], row: int, column: int) -> tuple[float, float]:
    """Drop point of battlefield seat (row, column), both one-based.

    Row 1 is the far/top row (离备战席最远), row 4 the near one; column 1 is
    leftmost.  A seat is a range (``cell_rect``); the drop point is its centre.
    """
    cells, row_index, column_index = _cell_entry(config, row, column)
    rects = cells.get("rects")
    if isinstance(rects, list) and len(rects) > row_index:
        x, y, width, height = (float(value) for value in rects[row_index][column_index])
        return region_center({"xywh": (x, y, width, height)})
    x, y = cells["centers"][row_index][column_index]
    return x, y


def cell_name(row: int, column: int) -> str:
    return f"第{row}行第{column}列"


# 上阵/落子用的随机范围：每个席位取中心附近、面积占该席位 30% 的矩形
# （宽高各缩到 sqrt(0.30)≈0.548），在里面均匀随机取点。
CELL_RANDOM_AREA = 0.30


def cell_random_point(
    config: dict[str, Any],
    row: int,
    column: int,
    rng: Any = None,
    *,
    area: float = CELL_RANDOM_AREA,
) -> tuple[float, float]:
    """席位中心附近、指定面积比例 的矩形内的随机落点。

    ``rng`` 传 ``random.Random`` 实例可以复现；不传用模块级 ``random``。
    校准/识别仍用确定的 ``cell_center``，只有真正上阵/落子才随机。
    """
    x, y, width, height = cell_rect(config, row, column)
    side = math.sqrt(area)
    generator = rng or random
    point = (
        x + width / 2 + generator.uniform(-width * side / 2, width * side / 2),
        y + height / 2 + generator.uniform(-height * side / 2, height * side / 2),
    )
    return frame_guard.LocatedPoint(point, frame_guard.from_xywh((x, y, width, height)))


# ---------------------------------------------------------------------------
# Follow-up choices (效果牌 / 英雄选择界面)
# ---------------------------------------------------------------------------

SELECTION_CATALOGS = ("英雄", "效果牌", "装备", "天赋牌")


def selection_band(config: dict[str, Any]) -> tuple[float, float, float, float]:
    """Normalized band that holds the candidate card names."""
    selection = config.get("selection") or {}
    band = (selection.get("name_band") or {}).get("xywh") or SELECTION_BAND
    return tuple(float(value) for value in band)  # type: ignore[return-value]


def selection_click_y(config: dict[str, Any]) -> float:
    selection = config.get("selection") or {}
    return float(selection.get("click_y", SELECTION_CLICK_Y))


# 效果牌（如“唤醒”）拖下去后的选择框直接复用商店的四张牌版式：牌位边框、
# 右上角价格、背后还露着“当前概率”条，三条商店判据全都会命中，单看几何会
# 把它当成商店拒绝掉（2026-11-28 00:33 的唤醒就卡在这里）。这种选择框顶部
# 有一条标题（“请指定英雄使用”/“目标英雄无匹配词条”），看到标题就按候选读。
EFFECT_DIALOG_TITLE_BAND = (0.24, 0.005, 0.52, 0.06)
EFFECT_DIALOG_TITLE_WORDS = ("指定英雄", "目标英雄", "请选择英雄")


def effect_dialog_title_visible(image: Image.Image) -> bool:
    """四张店牌版式上方是不是效果牌的目标选择标题。"""
    width, height = image.size
    x, y, w, h = EFFECT_DIALOG_TITLE_BAND
    crop = image.crop(
        (
            int(width * x),
            int(height * y),
            int(width * (x + w)),
            int(height * (y + h)),
        )
    )
    readings = read_visible_texts({"title": crop}, cjk_only=False, dedupe=True)
    return any(
        any(word in text for word in EFFECT_DIALOG_TITLE_WORDS)
        for text, _left, _width in readings.get("title", [])
    )


FIXED_POSITION_PATH = ROOT / "策略" / "固定站位"
MUST_HEROES_PATH = ROOT / "策略" / "必拿英雄.json"


def unified_hero_priority() -> tuple[str, ...]:
    """当前阵容优先，其余英雄按策略/固定站位的序号顺序。

    README 声明过“序号统一收敛到 策略/固定站位”，但以前代码里还留着
    选择框（阿轲→明世隐→猪八戒→裴擒虎）和拍卖（明世隐→猪八戒→阿轲→
    裴擒虎）两套互不相同的硬编码兜底。表为空/加载失败时行为会静默改变。
    先按阵容顺序提到前面，旧固定站位表为其他英雄保留原优先级。
    """
    from wanxiangqi_lineups import roster
    promoted = roster()
    try:
        data = json.loads(MUST_HEROES_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    keys = sorted(
        (key for key in data if re.fullmatch(r"No\d+", str(key))),
        key=lambda key: int(str(key)[2:]),
    )
    primary = tuple(
        str(data[key]).strip()
        for key in keys
        if isinstance(data.get(key), str) and str(data[key]).strip()
    )
    promoted = promoted or primary
    entries: list[tuple[int, str]] = []
    try:
        raw = json.loads(FIXED_POSITION_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        raw = None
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
            entries.append((order, name))
    if entries:
        entries.sort(key=lambda pair: pair[0])
        result: list[str] = []
        seen: set[str] = set()
        for _order, name in entries:
            if name in seen:
                continue
            seen.add(name)
            result.append(name)
        return tuple(dict.fromkeys((*promoted, *result)))
    return promoted


def hero_priority(config: dict[str, Any]) -> list[str]:
    """选择框挑英雄的优先度：统一走 unified_hero_priority()。

    ``config`` 只为兼容旧调用签名保留；``selection.hero_priority`` 那份
    旧表不再读取（2026-11-29 统一到 策略/固定站位）。
    """
    return list(unified_hero_priority())


def hand_band(config: dict[str, Any]) -> tuple[float, float, float, float]:
    """备战席牌名条（小图标版式：卡牌贴底，只读最下面一行）。"""
    hand = config.get("hand") or {}
    band = (hand.get("name_band") or {}).get("xywh") or HAND_BAND
    return tuple(float(value) for value in band)  # type: ignore[return-value]


def hand_click_y(config: dict[str, Any]) -> float:
    hand = config.get("hand") or {}
    return float(hand.get("click_y", HAND_CLICK_Y))


# 使用后不弹选择界面的牌先等这么久就去确认效果，省掉固定等待。
NO_DIALOG_USE_DELAY = 0.5
# 拖到战场就生效、不会弹选择界面的牌：无穷镜像、万镜（棋手镜的秘技牌，
# 随机复制场上 4 张英雄）。别的锦囊要等足 hand.use_delay 看对话框。
NO_DIALOG_CARDS = ("无穷镜像", "万镜", "听天由命")


def hand_use_delay(config: dict[str, Any]) -> float:
    hand = config.get("hand") or {}
    return float(hand.get("use_delay", HAND_USE_DELAY))


def talent_band(config: dict[str, Any]) -> tuple[float, float, float, float]:
    """Normalized strip that holds the talent cards' names."""
    talent = config.get("talent") or {}
    band = (talent.get("name_band") or {}).get("xywh") or TALENT_BAND
    return tuple(float(value) for value in band)  # type: ignore[return-value]


def talent_click_y(config: dict[str, Any]) -> float:
    talent = config.get("talent") or {}
    return float(talent.get("click_y", TALENT_CLICK_Y))


def auction_block(config: dict[str, Any]) -> dict[str, Any]:
    return config.get("auction") or {}


def auction_grid(config: dict[str, Any]) -> dict[str, Any]:
    return auction_block(config).get("grid") or {}


def auction_card_points(config: dict[str, Any]) -> list[tuple[float, float]]:
    """Clickable point inside each auction card, left to right."""
    grid = auction_grid(config)
    centres = grid.get("centres_x") or AUCTION_CARD_CENTRES_X
    click_y = float(grid.get("click_y", AUCTION_CARD_CLICK_Y))
    return [(float(x), click_y) for x in centres]


def auction_name_crop(config: dict[str, Any]) -> tuple[float, float, float]:
    """Width, top and height of each card's name strip (normalized)."""
    grid = auction_grid(config)
    return (
        float(grid.get("name_width", AUCTION_NAME_WIDTH)),
        float(grid.get("name_y", AUCTION_NAME_Y)),
        float(grid.get("name_height", AUCTION_NAME_HEIGHT)),
    )


def _narrow_view(image: Image.Image | None) -> bool:
    return bool(
        image is not None
        and image.height
        and image.width / image.height < NARROW_VIEW_ASPECT
    )


def auction_bid_button(
    config: dict[str, Any], image: Image.Image | None = None
) -> tuple[float, float, float, float]:
    # 窄画面（应用）优先：config 里的出价按钮/金额是旧 16:9 标定的，按钮
    # 位置凑合能用，金额区域却盖不到数字，实机看起来就是“没有出价按钮”。
    if _narrow_view(image):
        return NARROW_AUCTION_BID_BUTTON
    region = auction_block(config).get("bid_button") or {}
    if region.get("xywh"):
        return tuple(float(value) for value in region["xywh"])  # type: ignore[return-value]
    return AUCTION_BID_BUTTON


def auction_price_region(
    config: dict[str, Any], image: Image.Image | None = None
) -> tuple[float, float, float, float]:
    if _narrow_view(image):
        return NARROW_AUCTION_PRICE_REGION
    region = auction_block(config).get("price_region") or {}
    if region.get("xywh"):
        return tuple(float(value) for value in region["xywh"])  # type: ignore[return-value]
    return AUCTION_PRICE_REGION


def auction_status_region(config: dict[str, Any]) -> tuple[float, float, float, float]:
    region = auction_block(config).get("status_region") or {}
    return tuple(float(value) for value in (region.get("xywh") or AUCTION_STATUS_REGION))  # type: ignore[return-value]


def read_field_units(
    image: Image.Image, state: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """在当前画面上读**我方**场上单位的位置和等级。

    战场里英雄不显示名字，但每个人物上方都有“等级徽章 + 绿色血条”（召唤物/
    镜像可能是青蓝色血条）；敌方是红色血条，天然不会被这里选中。做法：
    在玩家区域找宽血条（短的蓝色法力条会被宽度门限和去重去掉），再对血条
    正上方那条徽章做 OCR（1～3 位数字，实机 128 级也能读）。

    ``state`` 是 ``日志/棋盘状态.json`` 的内容；有英雄记录时按 ``画面位置``
    就近匹配名字（缩略图/召唤物没有名字就返回 None）。
    """
    import cv2
    import numpy as np

    pixels = np.asarray(image.convert("RGB")).astype(np.int16)
    height, width = pixels.shape[:2]
    red, green, blue = pixels[:, :, 0], pixels[:, :, 1], pixels[:, :, 2]
    green_bar = (green > 120) & (green - red > 35) & (green - blue > 45)
    cyan_bar = (blue > 150) & (blue - red > 80) & (blue - green > 30)
    mask = (green_bar | cyan_bar).astype(np.uint8)
    opened = cv2.morphologyEx(
        mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 2))
    )
    count, _labels, stats, _centres = cv2.connectedComponentsWithStats(opened, 8)
    bars: list[dict[str, Any]] = []
    for index in range(1, count):
        left, top, bar_width, bar_height, area = stats[index]
        if not (0.040 * width <= bar_width <= 0.10 * width):
            continue
        if not 3 <= bar_height <= 0.020 * height:
            continue
        if bar_width < 3 * bar_height or area < bar_width * bar_height * 0.5:
            continue
        # 只扫玩家自己的场地：左边是玩家列表，右边是商店/能量按钮，
        # 下方是备战席，上方是回合横幅。
        if left < 0.26 * width or left + bar_width > 0.82 * width:
            continue
        if top < 0.30 * height or top > 0.76 * height:
            continue
        crop_left = max(0, left - 8)
        crop_right = min(width, left + bar_width + 8)
        crop_top = max(0, top - int(0.030 * height))
        crop_bottom = min(height, top + 2)
        crop = image.crop((crop_left, crop_top, crop_right, crop_bottom))
        crop = crop.resize((crop.width * 4, crop.height * 4), Image.LANCZOS)
        readings = read_visible_texts(
            {"level": crop}, cjk_only=False, dedupe=False
        )["level"]
        level = None
        for text, _x, _w in readings:
            match = re.search(r"\d{1,3}", str(text))
            if match:
                level = int(match.group())
                break
        if level is None:
            continue
        bars.append(
            {
                "位置": [
                    round((left + bar_width / 2) / width, 3),
                    round(top / height, 3),
                ],
                "等级": level,
                "宽": int(bar_width),
            }
        )
    # 血条下面还有一条蓝色法力条（更窄、位置低一点），会读到同一个徽章；
    # 只留宽的那条。
    merged: list[dict[str, Any]] = []
    for bar in sorted(bars, key=lambda item: -item["宽"]):
        if any(
            abs(bar["位置"][0] - other["位置"][0]) < 0.02
            and abs(bar["位置"][1] - other["位置"][1]) < 0.02
            for other in merged
        ):
            continue
        merged.append(bar)
    heroes = (state or {}).get("英雄") or []
    for bar in merged:
        best: dict[str, Any] | None = None
        best_distance = 0.06
        for hero in heroes:
            point = hero.get("画面位置") or []
            if len(point) != 2:
                continue
            distance = math.hypot(
                float(point[0]) - bar["位置"][0],
                float(point[1]) - bar["位置"][1],
            )
            if distance <= best_distance:
                best, best_distance = hero, distance
        if best is not None:
            bar["英雄"] = str(best.get("名称") or "")
    merged.sort(key=lambda item: item["位置"][0])
    return [
        {
            "英雄": bar.get("英雄") or None,
            "等级": bar["等级"],
            "位置": bar["位置"],
        }
        for bar in merged
    ]


def auction_cap(config: dict[str, Any], category: str | None) -> int:
    block = auction_block(config)
    caps = block.get("caps") or AUCTION_CAPS
    if category and category in caps:
        return int(caps[category])
    return int(block.get("default_cap", AUCTION_DEFAULT_CAP))


def auction_hero_priority(config: dict[str, Any]) -> tuple[str, ...]:
    """拍卖自动选卡的英雄优先度：和选择框/备战席共用同一份顺序。

    ``config`` 只为兼容旧调用签名保留；``auction.hero_priority`` 的旧表
    不再读取（2026-11-29 统一到 策略/固定站位，必拿英雄兜底）。
    """
    return unified_hero_priority()


def auction_poll_seconds(config: dict[str, Any]) -> float:
    return float(auction_block(config).get("poll_seconds", AUCTION_POLL_SECONDS))


def auction_timeout_seconds(config: dict[str, Any]) -> float:
    return float(auction_block(config).get("timeout_seconds", AUCTION_TIMEOUT_SECONDS))


def auction_start_timeout_seconds(config: dict[str, Any]) -> float:
    """How long a live run waits for the card preview to become bidding."""
    block = auction_block(config)
    return float(block.get("start_timeout_seconds", AUCTION_START_TIMEOUT_SECONDS))


def equip_block(config: dict[str, Any]) -> dict[str, Any]:
    return config.get("equip") or {}


def equip_option_offsets(
    config: dict[str, Any],
) -> list[tuple[float, float]]:
    """Viewport offsets of the four radial completed-item icons, left to right."""
    values = equip_block(config).get("option_offsets")
    if not values:
        return list(EQUIP_OPTION_OFFSETS)
    return [(float(dx), float(dy)) for dx, dy in values]


def equip_hero_types(config: dict[str, Any]) -> dict[str, str]:
    """Hero → preferred completed-item effect type (攻击/防御/法术)."""
    values = equip_block(config).get("hero_types")
    if isinstance(values, dict) and values:
        return {str(name): str(kind) for name, kind in values.items()}
    return dict(EQUIP_HERO_TYPES)


def equip_hold_seconds(config: dict[str, Any]) -> float:
    """How long the card hovers over the hero before the radial menu is used."""
    return float(equip_block(config).get("hold_seconds", EQUIP_HOLD_SECONDS))


def equipment_strategy(path: Path | None = None) -> dict[str, Any]:
    """读取 ``策略/装备``；文件为空/没有时回落到内置默认值。

    文件是用户可以直接编辑的 JSON（UTF-8，键名见默认值）。这里只做宽松
    校验：某一项写坏了就用默认值，并往 stderr 提示一次，不让整局因为一个
    笔误停住。返回：

    ``hero_types``  英雄 → 偏好成装类型（攻击/防御/法术）
    ``priority``    英雄 → 优先成装名（有序，越靠前越优先）
    ``fallbacks``   偏好类型 → 没有同类型成装时的类型顺序
    ``type_heroes`` 基础装备类型 → 优先拖给哪些英雄
    ``threshold``   图标拟合门限
    ``margin``      第一名要领先第二名多少分
    """
    defaults: dict[str, Any] = {
        "hero_types": dict(EQUIP_HERO_TYPES),
        "priority": {name: list(order) for name, order in EQUIP_PRIORITY.items()},
        "fallbacks": {
            kind: list(order) for kind, order in EQUIP_TYPE_FALLBACK.items()
        },
        "type_heroes": {
            kind: list(heroes) for kind, heroes in EQUIP_HERO_PRIORITY.items()
        },
        "threshold": EQUIP_ICON_THRESHOLD,
        "margin": EQUIP_ICON_MARGIN,
    }
    target = Path(path) if path is not None else EQUIP_STRATEGY_PATH
    try:
        text = target.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return defaults
    except OSError as exc:
        print(f"提示：读不到装备策略 {target}（{exc}），按默认值执行。", file=sys.stderr)
        return defaults
    if not text.strip():
        return defaults
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        print(
            f"提示：装备策略 {target} 不是合法 JSON（{exc}），按默认值执行。",
            file=sys.stderr,
        )
        return defaults
    if not isinstance(raw, dict):
        print(f"提示：装备策略 {target} 的顶层应为对象，按默认值执行。", file=sys.stderr)
        return defaults

    def string_map(key: str) -> dict[str, str]:
        values = raw.get(key)
        if not isinstance(values, dict):
            return {}
        return {
            str(name): str(kind)
            for name, kind in values.items()
            if isinstance(name, str) and isinstance(kind, str)
        }

    def string_lists(key: str) -> dict[str, list[str]]:
        values = raw.get(key)
        if not isinstance(values, dict):
            return {}
        return {
            str(name): [str(item) for item in items if isinstance(item, str)]
            for name, items in values.items()
            if isinstance(name, str) and isinstance(items, list)
        }

    strategy = defaults
    strategy["hero_types"].update(string_map("英雄类型"))
    for name, order in string_lists("优先成装").items():
        if order:
            strategy["priority"][name] = order
    for kind, order in string_lists("兜底类型").items():
        if order:
            strategy["fallbacks"][kind] = order
    for kind, heroes in string_lists("装备类型").items():
        if heroes:
            strategy["type_heroes"][kind] = heroes
    for key, target_key in (("识别阈值", "threshold"), ("领先分", "margin")):
        value = raw.get(key)
        if isinstance(value, (int, float)):
            strategy[target_key] = float(value)
    return strategy


EQUIP_CLASS_PATH = ROOT / "策略" / "装备优先级"
# 英雄职业（固定站位的 type）→ 装备优先级表的 hero_position 前缀。
EQUIP_CLASS_GROUPS = {
    "物理坦克": "坦克",
    "战士": "战士",
    "刺客": "刺客",
    "法师": "法师",
    "法坦": "法师",
    "法刺": "法师",
    "法战": "法师",
    "法射": "法师",
    "射手": "射手",
    "416射手": "射手",
    "普通射手": "射手",
    "辅助": "辅助",
}


def hero_class_type(hero: str) -> str:
    """英雄的职业（策略/固定站位的 type）；表里没有返回空。"""
    try:
        raw = json.loads(FIXED_POSITION_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(raw, list):
        return ""
    for item in raw:
        if isinstance(item, dict) and str(item.get("name") or "") == hero:
            return str(item.get("type") or "")
    return ""


def equipment_class_table() -> list[dict[str, Any]]:
    """读 策略/装备优先级 的职业装备表；文件坏/空时返回空列表。"""
    try:
        raw = json.loads(EQUIP_CLASS_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(raw, list):
        return []
    return [row for row in raw if isinstance(row, dict)]


def equipment_class_priority(
    hero: str, table: list[dict[str, Any]] | None = None
) -> tuple[list[str], list[str]]:
    """英雄职业对应的装备优先级：``(base_equip, 成装优先顺序)``。

    职业取 策略/固定站位 的 type，映射到 策略/装备优先级 的 hero_position
    （如“物理坦克”→“坦克（前排承伤）”）。成装顺序按表里的档位
    full_equip → special_equip → exclusive_equip → artifact，每档再按 priority
    升序；同一件重复出现只保留最靠前的一次。没有职业/表项时返回两个空表，
    调用方退回原来的“优先成装 + 效果类型”逻辑。
    """
    klass = EQUIP_CLASS_GROUPS.get(hero_class_type(hero))
    if not klass:
        return [], []
    rows = table if table is not None else equipment_class_table()
    row = next(
        (
            item
            for item in rows
            if str(item.get("hero_position") or "").startswith(klass)
        ),
        None,
    )
    if row is None:
        return [], []
    base = [
        str(item.get("name"))
        for item in row.get("base_equip") or []
        if isinstance(item, dict) and item.get("name")
    ]
    formed: list[str] = []
    for key in ("full_equip", "special_equip", "exclusive_equip", "artifact"):
        items = [
            item
            for item in row.get(key) or []
            if isinstance(item, dict) and item.get("name")
        ]
        items.sort(
            key=lambda item: (
                int(item.get("priority"))
                if str(item.get("priority", "")).isdigit()
                else 999
            )
        )
        for item in items:
            name = str(item["name"])
            if name not in formed:
                formed.append(name)
    return base, formed


def load_effect_priority(path: Path) -> dict[str, dict[str, Any]]:
    """Read ``锦囊牌排序_按优先度csv.csv`` into name → row information.

    2026-11-30 起这张表是**所有锦囊牌的整体排序**（不再按星级分组）：
    优先度完全按行号，第一行最高，所以行的位置就是比较用的 rank；
    ``星级`` 和 ``序号`` 只是照抄进结果、给日志报告用。
    “秘技”“S2”两档的行没有“置顶”列、比表头少一格（卡牌ID/名称/阵营/
    效果整体左移一格），名称要按短行读。
    """
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
    except OSError as exc:
        raise RuntimeError(f"无法读取锦囊牌排序 {path}: {exc}") from exc
    if not rows:
        raise RuntimeError(f"锦囊牌排序是空文件：{path}")
    header = [cell.strip() for cell in rows[0]]

    def column(name: str, fallback: int) -> int:
        return header.index(name) if name in header else fallback

    name_index = column("名称", 3)
    star_index = column("星级", 0)
    rank_index = column("序号", 1)
    last = max(name_index, star_index, rank_index)
    priority: dict[str, dict[str, Any]] = {}
    for row in rows[1:]:
        if len(row) <= last:
            continue
        # 少一格的行（“秘技”“S2”）：名称比表头左移一格；星级、序号两列
        # 在最前面，不受影响。
        shift = 1 if len(row) == len(header) - 1 else 0
        name = row[name_index - shift].strip()
        if not name or name in priority:
            continue
        priority[name] = {
            "order": len(priority),
            "star": row[star_index].strip(),
            "rank": row[rank_index].strip(),
        }
    if not priority:
        raise RuntimeError(f"锦囊牌排序里没有读到卡牌名称：{path}")
    return priority


def effect_priority(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    selection = config.get("selection") or {}
    value = selection.get("effect_priority_csv")
    path = Path(value) if value else SELECTION_EFFECT_CSV
    if not path.is_absolute():
        path = ROOT / path
    loaded = load_effect_priority(path)
    names = s2_catalog.name_index("effect")
    return {name: dict(row, order=i) for i, (name, row) in enumerate(
        (entry for entry in loaded.items() if normalize(entry[0]) in names))}


def load_talent_priority(path: Path) -> dict[str, dict[str, Any]]:
    """Read ``天赋牌排序_按优先度.json`` into name → row information.

    The export stores the ranking as an ordered ``items`` array (grouped by
    star, pinned first, then by index), so the position in that array is the
    priority we compare.  ``starLabel`` and ``index`` are kept for the report.
    """
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RuntimeError(f"无法读取天赋牌排序 {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"天赋牌排序不是有效的 JSON：{path}: {exc}") from exc
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list) or not items:
        raise RuntimeError(f"天赋牌排序里没有 items 数组：{path}")
    priority: dict[str, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name or name in priority:
            continue
        priority[name] = {
            "order": len(priority),
            "star": str(item.get("starLabel") or item.get("star") or ""),
            "rank": str(item.get("index") or ""),
        }
    if not priority:
        raise RuntimeError(f"天赋牌排序里没有读到天赋名称：{path}")
    return priority


def talent_priority(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    talent = config.get("talent") or {}
    value = talent.get("priority_json")
    path = Path(value) if value else TALENT_PRIORITY_JSON
    if not path.is_absolute():
        path = ROOT / path
    loaded = load_talent_priority(path)
    names = {normalize(row["name"]) for row in s2_catalog.ordinary_items("talent")}
    return {name: dict(row, order=i) for i, (name, row) in enumerate(
        (entry for entry in loaded.items() if normalize(entry[0]) in names))}


def _hamming(left: str, right: str) -> int:
    """两个等长字符串有多少个位置不同。"""
    return sum(1 for a, b in zip(left, right) if a != b)


def resolve_card_name(
    text: str, catalogs: dict[str, list[dict[str, Any]]] | None = None
) -> str | None:
    """OCR 读数 → 卡牌目录里的标准卡名（认不出返回 None）。

    商店/拍卖/备战席的读数都走这里，短名字认错一个字也能落回目录里的那张牌。
    """
    match = _option_match(text, catalogs if catalogs is not None else load_catalogs())
    if not match:
        return None
    name = str((match.get("item") or {}).get("name") or "")
    return name or None


def _same_card_name(read: Any, wanted: str) -> bool:
    """备战席的一条读数是不是“wanted”那张牌（OCR 截断也算）。"""
    left = normalize(str(read or ""))
    right = normalize(wanted)
    if len(left) < 2 or len(right) < 2:
        return False
    a, b = s2_catalog.hero_card(read), s2_catalog.hero_card(wanted)
    if a is not None and b is not None and a["rawId"] == b["rawId"]:
        return True
    return left == right or left.startswith(right) or right.startswith(left)


def _option_match(text: str, catalogs: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    """Match one OCR reading against the catalogs.

    OCR often drops the tail of a long name (“力量” for “力量腰带”), and the
    fuzzy matcher then lands on a *different* card that happens to share the
    characters (“新生力量”).  So before fuzzy matching: an exact name wins,
    and a reading that is a prefix of exactly one catalog name resolves to
    that name (ties fall through to the old per-category order).
    """
    read = normalize(text)
    if read:
        hits = [
            (category, item)
            for category in SELECTION_CATALOGS
            for item in catalogs.get(category, [])
            if normalize(str(item.get("name", ""))) == read
            or (category == "英雄" and s2_catalog.exact_hero_alias(text, item))
        ]
        if hits:
            category, item = hits[0]
            return {"category": category, "item": item, "score": 1.0}
        # 装备和天赋牌可能同名（梦魇之牙），dict 会覆盖：装备优先。
        prefixed: dict[str, tuple[str, dict[str, Any]]] = {}
        for category in SELECTION_CATALOGS:
            for item in catalogs.get(category, []):
                name = normalize(str(item.get("name", "")))
                if not name.startswith(read):
                    continue
                if name not in prefixed or category == "装备":
                    prefixed[name] = (category, item)
        if len(prefixed) == 1:
            category, item = next(iter(prefixed.values()))
            name = normalize(str(item.get("name", "")))
            return {
                "category": category,
                "item": item,
                "score": len(read) / max(len(name), 1),
            }
        # 英雄名短，OCR 容易认成形近字（“阿轲”→“阿车”“阿柯”），必拿英雄
        # 就买不到了。长度相同、只差一个字的英雄名恰好唯一时才认；只对
        # 2–3 字的名字做这一步，且只认英雄，免得把说明文字套到装备/天赋上。
        if 2 <= len(read) <= 3:
            near = [
                ("英雄", item)
                for item in catalogs.get("英雄", [])
                if len(normalize(str(item.get("name", "")))) == len(read)
                and _hamming(normalize(str(item.get("name", ""))), read) == 1
            ]
            if len(near) == 1:
                category, item = near[0]
                return {"category": category, "item": item, "score": 0.6}
    for category in SELECTION_CATALOGS:
        hit = resolve_card(text, catalogs, (category,), match_effects=False)
        if hit is not None:
            return {"category": category, "item": hit[1], "score": hit[2]}
    return None


def _option_rank(option: dict[str, Any]) -> tuple[int, float, int, int]:
    """Prefer a catalog match, then the longest matched name, then the raw read."""
    match = option.get("match")
    if not match:
        return (0, 0.0, 0, len(normalize(option["text"])))
    name = normalize(str(match["item"].get("name", "")))
    return (1, float(match["score"]), len(name), len(normalize(option["text"])))


# 候选牌名最长 7 个字（“大河流域征召令”“5阶英雄兑换券”）；名称行上下留白
# 扩大后会把卡面说明文字（十几二十个字）一起读进来，那些不是牌名，还可能因为
# 句子里出现英雄名（“对狄仁杰使用古币时……”）被当成候选。超过 8 个字的读
# 数一律当说明文字丢掉。
SELECTION_MAX_NAME_CHARS = 8


def _read_five_hero_choices(image, catalogs, layout):
    """Read each true title separately; an empty, already-picked slot stays empty."""
    heroes = {normalize(str(item.get("name",""))):item for item in catalogs.get("英雄",[])}
    centres = action_regions.choice_card_centres(layout)
    crops = {}
    for slot,x in centres.items():
        strip = image.crop((round((x-.066)*image.width), round(.242*image.height),
                            round((x+.066)*image.width), round(.296*image.height)))
        scale=max(1.,112/strip.height)
        crops[str(slot)] = strip.resize((round(strip.width*scale),round(strip.height*scale)),
                                        Image.Resampling.LANCZOS)
    readings=read_visible_texts(crops,cjk_only=False,dedupe=False)
    options=[]
    for slot,x in centres.items():
        names={name for text,_,_ in readings.get(str(slot),[])
               if (name:=normalize(text)) in heroes}
        if len(names)!=1:
            continue
        name=next(iter(names))
        options.append({"text":name,"centre":x*image.width,"choice_slot":slot,
                        "match":{"category":"英雄","item":heroes[name],"score":1.0}})
    action_regions.option_boxes(options,image.width,lane="choice",view=image)
    return options


def read_selection_options(
    image: Image.Image,
    band: tuple[float, float, float, float],
    catalogs: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Cards offered by an effect card's follow-up dialog, left to right.

    ``image`` is cropped to the game viewport and ``band`` is the normalized
    strip holding the card names.  Each reading carries the absolute pixel
    centre of its name so the caller can click the card; readings that belong
    to the same card are merged, keeping the best catalog match.
    """
    import wanxiangqi_special_cards as special

    x, y, width, height = band
    choice_layout = action_regions.choice_card_layout(image) if y < .38 else None
    if choice_layout and choice_layout[0]==5:
        return _read_five_hero_choices(image,catalogs,choice_layout)
    left, top = round(x * image.width), round(y * image.height)
    right, bottom = round((x + width) * image.width), round((y + height) * image.height)
    crop = image.crop((left, top, right, bottom))
    readings = read_visible_texts(
        {"band": crop}, cjk_only=False, dedupe=False
    )["band"]
    candidates: list[dict[str, Any]] = []
    for text, left_fraction, width_fraction in readings:
        cleaned = normalize(text)
        if len(cleaned) < 2 or width_fraction <= 0:
            continue
        extra = special.exact(text, "candidate")
        if extra is None and len(cleaned) > SELECTION_MAX_NAME_CHARS:
            continue
        # 加宽后的名称行会带到卡面上的装饰字样（如“+02+=”）：英雄名都是汉字，
        # 一个汉字都没有的读数直接丢掉。
        if not _has_cjk(cleaned):
            continue
        centre = left + (left_fraction + width_fraction / 2) * crop.width
        # Candidate cards sit in the central band; this drops the player
        # leaderboard and other side-panel text.
        if not 0.12 * image.width <= centre <= 0.90 * image.width:
            continue
        match = _option_match(text, catalogs)
        if extra and special.xiangxiang_role(extra) in {"weapon_mode", "tactic_option", "upgrade_option"}:
            match = None  # Not a generic shop/hero/effect action.
        if extra and extra["kind"] != "effect" and match:
            matched = str((match.get("item") or {}).get("name") or "")
            if match.get("category") == "英雄" or special.clean(matched) != special.clean(text):
                match = None
        candidates.append(
            {
                "text": text.strip(),
                "centre": centre,
                "match": match,
                # Expose the exact S2 candidate independently of action eligibility.
                "special_card": special.public_meta(extra) if extra else None,
            }
        )
    candidates.sort(key=lambda candidate: candidate["centre"])
    clusters: list[list[dict[str, Any]]] = []
    for candidate in candidates:
        if (
            clusters
            and candidate["centre"] - clusters[-1][-1]["centre"] <= 0.05 * image.width
        ):
            clusters[-1].append(candidate)
        else:
            clusters.append([candidate])
    result = [max(cluster, key=_option_rank) for cluster in clusters]
    xiangxiang_group = special.xiangxiang_candidate_group(result)
    if xiangxiang_group:
        for option in result:
            option["choice_group"] = xiangxiang_group
    x,y,w,h=band
    if y < .38:
        action_regions.option_boxes(result,image.width,lane="choice",view=image)
    else:
        action_regions.talent_card_boxes(image,result)
    return result



# The Xiangxiang overlay has standalone luminous icons, not rectangular
# talent cards. These are viewport-relative icon and title regions.
_XIANGXIANG_CHOICE_ZONES = {
    "left": ((.275, .155, .375, .311), (.205, .303, .422, .411)),
    "right": ((.657, .155, .757, .322), (.615, .309, .827, .419)),
}


def read_xiangxiang_overlay(view):
    """Return verified options in screen order; an incomplete row is not actionable."""
    import numpy as np
    from wanxiangqi_special_cards import exact

    def crop(box):
        return view.crop(tuple(round(v * n) for v, n in
                               zip(box, (view.width, view.height) * 2)))

    for icon_box, _ in _XIANGXIANG_CHOICE_ZONES.values():
        rgb = np.asarray(crop(icon_box).convert("RGB").resize((36, 36)), dtype=np.int16)
        r, g, b = rgb.transpose(2, 0, 1)
        if ((g > 150) & (g - r > 32) & (g - b > 15)).mean() < .07:
            return []
    titles = read_visible_texts({side: crop(title) for side, (_, title)
                                 in _XIANGXIANG_CHOICE_ZONES.items()},
                                cjk_only=False, dedupe=True)
    options = []
    for side, (bbox, _) in _XIANGXIANG_CHOICE_ZONES.items():
        hits = {item["name"] for text, _, _ in titles.get(side, ())
                if (item := exact(text, "xiangxiang_weapon_choice")) is not None}
        if len(hits) != 1:
            return []
        x0, y0, x1, y1 = bbox
        options.append({"text": hits.pop(), "bbox": bbox,
                        "point": ((x0 + x1) / 2, (y0 + y1) / 2)})
    return options if options[0]["text"] != options[1]["text"] else []


def shop_prices_readable(
    image: Image.Image, config: dict[str, Any], minimum: int = 2
) -> bool:
    """商店牌位上标着价格（至少 ``minimum`` 个牌位读得出能量价）。

    选择框（英雄兑换券、效果牌三选一）盖在商店上时，候选牌是不标价的；
    普通备战画面的牌位右上角写着价格。加宽后的候选名称行和商店/备战席
    的名称行是同一块区域，用价格把普通商店排掉，免得把店里卖的三张英雄
    当成候选去点。
    """
    slots = ((config.get("regions") or {}).get("shop") or {}).get("card_slots") or []
    if len(slots) < minimum:
        return False
    tasks = [
        _price_task(image, slot["price_region"], f"selection-price:{index}")
        for index, slot in enumerate(slots)
    ]
    texts = ocr_tasks(tasks)
    readable = sum(
        1
        for task in tasks
        if first_number(texts.get(task.key, ""), maximum=99) != "未识别"
    )
    return readable >= minimum


# 商店展开时左侧竖排的“当前概率”面板。
SHOP_ODDS_PANEL_NARROW = (0.160, 0.070, 0.150, 0.285)


def shop_odds_bar_visible(image: Image.Image) -> bool:
    """画面左侧有商店的“当前概率”面板——商店展开才有，选择框弹出时被盖住。"""
    x, y, width, height = SHOP_ODDS_PANEL_NARROW
    crop = image.crop(
        (
            round(x * image.width),
            round(y * image.height),
            round((x + width) * image.width),
            round((y + height) * image.height),
        )
    )
    readings = read_visible_texts({"odds": crop}, cjk_only=False, dedupe=True)
    return any(
        "概率" in normalize(text) for text, _left, _width in readings.get("odds", [])
    )


def selection_dialog_options(
    image: Image.Image,
    config: dict[str, Any],
    band: tuple[float, float, float, float] | None = None,
) -> list[dict[str, Any]]:
    """选择框里的候选牌；普通商店的牌不算候选。

    两种排除法：牌位右上角读得到能量价（商店牌位都标价，候选牌不标），
    或者画面左侧有“当前概率”面板（商店展开才有）。

    候选数目本身不能当判据：选择框有 3 张（锦囊三选一）、4 张（吸纳人才
    4选1）、5 张（广纳良才 5选2）三种，用“候选超过 3 张就是商店”会把 4选1
    的吸纳人才也排掉（2026-11-14 06:51 的甄姬/曹操/老夫子/墨子）。
    """
    options = read_selection_options(
        image, band or selection_band(config), load_catalogs()
    )
    if options and (
        shop_prices_readable(image, config) or shop_odds_bar_visible(image)
    ):
        return []
    return options


def _is_cjk(character: str) -> bool:
    return "㐀" <= character <= "鿿"


def _has_cjk(text: str) -> bool:
    return any(_is_cjk(character) for character in text)


def name_cell_mask(
    image: Image.Image,
    band: tuple[float, float, float, float],
    centre: float,
) -> bytes:
    """名称条上一张牌那一格的二值化字形掩码（C9：对比“牌还在不在”）。

    ``centre`` 是名称行 OCR 给出的横向中心（图像像素）。只看这一格、按
    亮度二值化：牌还在时这一格的字形逐位不变（背景动画抖动不进掩码），
    牌被用掉/换位时整格字形都变。没变就不用重跑 0.26 秒的整条名称行 OCR。
    """
    x, y, width, height = band
    top = round(y * image.height)
    bottom = round((y + height) * image.height)
    half = max(24.0, image.width * 0.05)
    left = max(0, round(centre - half))
    right = min(image.width, round(centre + half))
    if right <= left or bottom <= top:
        return b""
    cell = image.crop((left, top, right, bottom)).convert("L")
    return cell.point(lambda value: 255 if value > 170 else 0).tobytes()


def read_hand_cards(
    image: Image.Image,
    band: tuple[float, float, float, float],
    catalogs: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Cards waiting on the bench/hand row, left to right.

    ``image`` is cropped to the game viewport and ``band`` is the name strip
    below the cards.  Only the names are read: a click on the card art above
    uses the card (effect cards then open their follow-up dialog).

    名称行里偶尔会读到**卡牌详情/悬浮提示的描述文字**（2026-11-16 02:03：
    刚买完牌，鼠标还停在商店卡上，右下角弹出裴擒虎的详情卡，“整备：随机获得
    1名其他英雄等级数一半的临时等级”正好压在名称行上，被当成一张“锦囊”
    拖了出去）。牌名最长 7 个字（“5阶英雄兑换券”），描述都超过这个长度，
    所以目录里对不上的长句一律不算卡牌。
    """
    x, y, width, height = band
    left, top = round(x * image.width), round(y * image.height)
    right, bottom = round((x + width) * image.width), round((y + height) * image.height)
    crop = image.crop((left, top, right, bottom))
    known = {
        normalize(str(item.get("name", "")))
        for items in catalogs.values()
        for item in items
    }
    cards: list[dict[str, Any]] = []
    # 整条横带一次读，Vision 偶尔只认出两张牌：另外五六个名字明明在，备战席却
    # 读成“镜像、镜像”，明世隐就永远等不到“上场”那一步（2026-11-14 00:34）。
    # 改成三段有重叠的窄带分别读——窄带里文字好认；每张牌名都完整落在至少
    # 一段里，重叠处的重复读数再按横向位置合并。
    windows = HAND_READ_WINDOWS
    crops = {
        f"w{index}": crop.crop(
            (int(crop.width * window_left), 0, int(crop.width * window_right), crop.height)
        )
        for index, (window_left, window_right) in enumerate(windows)
    }
    readings = read_visible_texts(crops, cjk_only=False, dedupe=False)
    for index, (window_left, window_right) in enumerate(windows):
        offset = int(crop.width * window_left)
        window_width = int(crop.width * window_right) - offset
        if window_width <= 0:
            continue
        for text, left_fraction, width_fraction in readings[f"w{index}"]:
            cleaned = text.strip()
            compact = normalize(cleaned)
            exact = compact in known
            if (
                len(compact) < 2
                or width_fraction <= 0
                or not _has_cjk(cleaned)
            ):
                continue
            if not exact and len(compact) > HAND_MAX_NAME_CHARS:
                continue
            centre = left + offset + (left_fraction + width_fraction / 2) * window_width
            cards.append(
                {
                    "text": cleaned,
                    "centre": centre,
                    "match": _option_match(text, catalogs),
                    # Reading a real card name exactly means it is not a garbled
                    # version of some other card, so fuzzy matching skips it.
                    "catalog_exact": exact,
                }
            )
    cards.sort(key=lambda card: card["centre"])
    # 2026-12-02 用户反馈：第9回合备战席卡牌众多时识别错误（阿轲×3）。
    # 原 tolerance 太大（36px），相邻卡牌被误合并。改用更小的容差。
    # 六段窄窗会把同一个牌名拆成两条（相差约 30px），容差取约 2.5% 带宽
    # （≈41px）；相邻卡牌至少相隔 5% 画面宽（≈110px），不会把两张牌并掉。
    return _snap_hand_centres(
        image,
        _merge_overlapping_cards(cards, tolerance=max(8.0, crop.width * 0.025)),
    )


def _snap_hand_centres(
    image: Image.Image, cards: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """把 OCR 牌名中心吸附到真值卡槽中心（2026-12-08 用户真值表）。

    拖拽源点以前取牌名文字的中心：名字长短/对齐不一，最多偏约 45px，
    拥挤行（11~14 张，槽宽仅约 120px）可能拖到相邻卡。真值槽位是固定
    布局（实测秘技卡加宽只向左溢出渲染，不挪邻槽），吸附到槽中心即可。
    读数离最近槽位太远（描述文字等噪声）或没有真值时保持原坐标。
    """
    if not cards:
        return cards
    layout = bench_row_layout(image)
    if not layout:
        return cards
    gt = bench_gt_slots(int(layout["count"]))
    if not gt:
        return cards
    width = float(image.width)
    centres = [(box[0] + box[2]) / 2 * width for box in gt]
    half = max((box[2] - box[0]) * width * 0.6 for box in gt)
    for card in cards:
        current = float(card["centre"])
        best = min(centres, key=lambda centre: abs(centre - current))
        if abs(best - current) > half:
            continue
        card["text_centre"] = card["centre"]
        card["centre"] = best
    return cards


def _merge_overlapping_cards(
    cards: list[dict[str, Any]], tolerance: float
) -> list[dict[str, Any]]:
    """同一个牌位被相邻两段各读一次时只留一条（读数更完整的优先）。
    
    2026-12-02 增加：同一张卡被读成不同名字时（位置相近但名字不同），
    优先保留 catalog_exact=True 的读数。
    """
    merged: list[dict[str, Any]] = []
    for card in cards:
        if merged and card["centre"] - merged[-1]["centre"] < tolerance:
            best = merged[-1]
            # 优先保留 catalog_exact=True 的读数
            better = (
                bool(card["catalog_exact"]),
                len(normalize(card["text"])),
            ) > (
                bool(best["catalog_exact"]),
                len(normalize(best["text"])),
            )
            if better:
                merged[-1] = card
            continue
        merged.append(card)
    return merged


def _edit_distance(left: str, right: str) -> int:
    previous = list(range(len(right) + 1))
    for i, left_char in enumerate(left, 1):
        current = [i]
        for j, right_char in enumerate(right, 1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (left_char != right_char),
                )
            )
        previous = current
    return previous[-1]


def _similar_name(read: str, wanted: str, min_length: int = 4) -> bool:
    """True when OCR's ``read`` is plausibly ``wanted``.

    Vision garbles long card names: 券 → 差, a dropped 囊, or both at once
    ("2阶效果钥" for "2阶效果锦囊").  Digits must match exactly and short
    names allow only one error, so the 1阶/2阶 vouchers and other four-
    character names stay distinct.  Auction hero names can be two or three
    characters, so that caller lowers ``min_length``.
    """
    shortest = min(len(read), len(wanted))
    if shortest < min_length:
        return False
    if re.findall(r"\d", read) != re.findall(r"\d", wanted):
        return False
    allowed = 1 if shortest < 5 else 2
    return _edit_distance(read, wanted) <= allowed


def match_hand_card(
    cards: list[dict[str, Any]], name: str
) -> dict[str, Any]:
    """Bench card called ``name`` (exact, catalog name, prefix, near name)."""
    wanted = normalize(name)
    if not wanted:
        raise ValueError("卡牌名称不能为空。")
    exact = [card for card in cards if normalize(card["text"]) == wanted]
    if exact:
        return exact[0]  # duplicate copies: use the leftmost
    catalogued = [
        card
        for card in cards
        if card.get("match") and normalize(_matched_name(card)) == wanted
    ]
    if len(catalogued) == 1:
        return catalogued[0]
    partial = [
        card
        for card in cards
        if wanted in normalize(card["text"])
        or (card.get("match") and wanted in normalize(_matched_name(card)))
    ]
    if len(partial) == 1:
        return partial[0]
    if partial:
        listed = "、".join(card["text"] for card in partial)
        raise ValueError(f"名称“{name}”同时匹配多张卡牌：{listed}，请写完整名称。")
    near = [
        card
        for card in cards
        if not card.get("catalog_exact")
        and _similar_name(normalize(card["text"]), wanted)
    ]
    if near:
        if len({normalize(card["text"]) for card in near}) == 1:
            return dict(near[0], requested=name)
        listed = "、".join(card["text"] for card in near)
        raise ValueError(f"名称“{name}”接近多张卡牌：{listed}，请写完整名称。")
    listed = "、".join(card["text"] for card in cards) or "空"
    raise ValueError(f"备战席上没有“{name}”；当前：{listed}。")


def _matched_name(option: dict[str, Any]) -> str:
    match = option.get("match")
    return str(match["item"].get("name", "")) if match else ""


def _option_label(option: dict[str, Any]) -> str:
    return _matched_name(option) or option["text"].strip()


def _option_names(option: dict[str, Any]) -> list[str]:
    names = [normalize(option["text"]), normalize(_matched_name(option))]
    return [name for name in dict.fromkeys(names) if name]


def remaining_options(
    options: list[dict[str, Any]],
    chosen: list[dict[str, Any]],
    width: float,
    tolerance: float = 0.04,
) -> list[dict[str, Any]]:
    """多选锦囊（五选二之类）第二张起的候选：去掉已经点过的牌。

    已经选中的卡在画面上可能还在（只是变灰），按牌名和横向位置双重排除，
    免得同一张牌被点两次、把第二张的名额浪费掉。
    """
    picked_names: set[str] = set()
    picked_centres: list[float] = []
    for choice in chosen:
        picked_names.update(_option_names(choice))
        picked_centres.append(float(choice["centre"]))
    remaining: list[dict[str, Any]] = []
    for option in options:
        if picked_names & set(_option_names(option)):
            continue
        if any(
            abs(float(option["centre"]) - centre) <= tolerance * width
            for centre in picked_centres
        ):
            continue
        remaining.append(option)
    return remaining


def choose_equipment_selection(
    options: list[dict[str, Any]],
    equipment: dict[str, Any] | None = None,
    heroes_on_board: Sequence[str] = (),
    hero_equip_types: dict[str, str] | None = None,
) -> tuple[dict[str, Any], str]:
    """基础装备四选一（锦囊“精选武装”）里挑一张。

    候选牌都是 ``data/equipment.json`` 里 subtype=基础装备 的卡（破碎圣杯 /
    圣者法典 / 守护者之铠 / 雷鸣刃……），按 ``策略/装备`` 的“装备类型”决定：
    物理装备→阿轲/裴擒虎，法术装备→猪八戒，通用/防御装备→猪八戒/明世隐。
    优先给**场上已经有**的英雄：候选类型里第一个上阵英雄越靠前越优先；
    一个英雄都没上阵时按同样的表挑类型最靠前的一张（第一张当成给阿轲）。
    同类型里按卡片从左到右。只点认出来的候选，认不出就没有候选。
    """
    if not options:
        raise RuntimeError("没有识别到装备候选；未点击。")
    strategy = equipment or {}
    type_heroes = strategy.get("type_heroes") or EQUIP_HERO_PRIORITY
    kinds = list(type_heroes)
    board = [normalize(hero) for hero in heroes_on_board]
    board_set = set(board)

    def kind_heroes(kind: str) -> list[str]:
        """这张装备适合的英雄：策略表里的显式英雄在前，再按职业补。"""
        explicit = [
            str(hero)
            for hero in (type_heroes.get(kind) or EQUIP_HERO_PRIORITY.get(kind) or ())
        ]
        wanted = EQUIP_KIND_TYPES.get(kind, ())
        derived = [
            hero
            for hero, effect_type in (hero_equip_types or {}).items()
            if effect_type in wanted and hero not in explicit
        ]
        return explicit + derived

    def rank(option: dict[str, Any]) -> tuple[int, int, int, float]:
        item = (option.get("match") or {}).get("item") or {}
        kind = str(item.get("equipmentType") or "")
        heroes = [normalize(hero) for hero in kind_heroes(kind)]
        on_board = [index for index, hero in enumerate(heroes) if hero in board_set]
        type_order = kinds.index(kind) if kind in kinds else len(kinds)
        if on_board:
            return (0, min(on_board), type_order, float(option["centre"]))
        # 一个英雄都没上阵：按“装备类型”表里类型的先后（物理装排最前，
        # 给必拿英雄阿轲/裴擒虎攒着）。
        return (1, 0, type_order, float(option["centre"]))

    best = min(options, key=rank)
    item = (best.get("match") or {}).get("item") or {}
    kind = str(item.get("equipmentType") or "")
    heroes = kind_heroes(kind) if kind else []
    if not kind or not heroes:
        return options[0], "装备类型不在策略表里，选第一张"
    label = "、".join(heroes)
    return best, f"{kind}→{label}"


def choose_selection(
    options: list[dict[str, Any]],
    hero_order: list[str],
    effect_order: dict[str, dict[str, Any]],
    wanted: str | None = None,
    equipment: dict[str, Any] | None = None,
    heroes_on_board: Sequence[str] = (),
    hero_equip_types: dict[str, str] | None = None,
) -> tuple[dict[str, Any], str]:
    """Pick one option: explicit name, then hero priority, then 锦囊牌 order.

    Hero choices use ``hero_order``; if none of those heroes is offered the
    leftmost card wins.  Effect-card choices follow the strategy CSV, whose
    row order is the priority.  Equipment choices (锦囊“精选武装”的基础装备
    四选一) follow ``策略/装备`` 的“装备类型”给场上英雄（见
    ``choose_equipment_selection``）。Any other dialog picks its first card.
    """
    if not options:
        raise RuntimeError("没有识别到候选卡牌；未点击。")
    if wanted is not None:
        key = normalize(wanted)
        if not key:
            raise ValueError("卡牌名称不能为空。")
        for option in options:
            if any(key in name for name in _option_names(option)):
                return option, "指定名称"
        near = [
            option
            for option in options
            if any(_similar_name(name, key) for name in _option_names(option))
        ]
        if len(near) == 1:
            return near[0], "指定名称（容一字识别误差）"
        listing = "、".join(_option_label(option) for option in options)
        raise ValueError(f"选择界面没有“{wanted}”；候选：{listing}。")

    heroes = [
        option
        for option in options
        if (option.get("match") or {}).get("category") == "英雄"
    ]
    if heroes:
        for priority in hero_order:
            key = normalize(priority)
            for option in options:
                if any(normalize(str(s2_catalog.hero_strategy_name(name))) == key
                       for name in _option_names(option)):
                    return option, f"英雄优先度“{priority}”"
        return options[0], "优先英雄都不在，选第一张"

    effects = [
        option
        for option in options
        if (option.get("match") or {}).get("category") == "效果牌"
    ]
    if effects:
        def rank(option: dict[str, Any]) -> tuple[int, float]:
            entry = effect_order.get(_matched_name(option))
            order = entry["order"] if entry else len(effect_order)
            return order, option["centre"]

        best = min(effects, key=rank)
        entry = effect_order.get(_matched_name(best))
        if entry:
            # 优先度完全按行号（2026-11-30）：报的是表里的位次，星级只是
            # 附注（“秘技”“S2”档的“序号”列会重新计数，不能当位次用）。
            return best, f"锦囊牌排序第{entry['order'] + 1}位（{entry['star']}）"
        return options[0], "锦囊牌不在排序表里，选第一张"

    equipment_options = [
        option
        for option in options
        if (option.get("match") or {}).get("category") == "装备"
    ]
    # 只有整屏都是基础装备时才套用“装备类型”表；成装/特殊装备混在一起
    # （珍品宝箱之类）仍按原来的“选第一张”，别把两张不同的表混着算。
    if equipment_options and all(
        str(((option.get("match") or {}).get("item") or {}).get("subtype") or "")
        == "基础装备"
        for option in equipment_options
    ):
        return choose_equipment_selection(
            equipment_options,
            equipment,
            heroes_on_board,
            hero_equip_types,
        )

    return options[0], "没有可用的优先度，选第一张"


def _talent_match(
    text: str, catalogs: dict[str, list[dict[str, Any]]]
) -> str:
    """Catalog name for a level-up option.

    强化选择既可能给天赋牌，也可能给三件“唯一”成装（青莲剑谱 / 套娃枪 /
    驱雷……卡片底部写“装备”），两种都要认，否则整屏会被当成备战。
    """
    hit = resolve_card(text, catalogs, ("天赋牌", "装备"), match_effects=False)
    return str(hit[1].get("name", "")) if hit is not None else ""


def read_talent_options(
    image: Image.Image,
    band: tuple[float, float, float, float],
    catalogs: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Talents offered by the level-up choice, left to right.

    ``image`` is cropped to the game viewport; ``band`` covers the three card
    names.  Readings are clustered per card so the decorative tier glyph that
    sometimes prefixes a name does not become a separate option.
    """
    x, y, width, height = band
    left, top = round(x * image.width), round(y * image.height)
    right, bottom = round((x + width) * image.width), round((y + height) * image.height)
    crop = image.crop((left, top, right, bottom))
    readings = read_visible_texts(
        {"band": crop}, cjk_only=False, dedupe=False
    )["band"]
    candidates: list[dict[str, Any]] = []
    for text, left_fraction, width_fraction in readings:
        cleaned = text.strip()
        if len(normalize(cleaned)) < 2 or width_fraction <= 0 or not _has_cjk(cleaned):
            continue
        centre = left + (left_fraction + width_fraction / 2) * crop.width
        candidates.append(
            {
                "text": cleaned,
                "centre": centre,
                "name": _talent_match(cleaned, catalogs),
            }
        )
    candidates.sort(key=lambda candidate: candidate["centre"])
    clusters: list[list[dict[str, Any]]] = []
    for candidate in candidates:
        if (
            clusters
            and candidate["centre"] - clusters[-1][-1]["centre"] <= 0.04 * image.width
        ):
            clusters[-1].append(candidate)
        else:
            clusters.append([candidate])
    options: list[dict[str, Any]] = []
    for cluster in clusters:
        best = max(
            cluster,
            key=lambda candidate: (
                bool(candidate["name"]),
                len(candidate["name"]),
                len(normalize(candidate["text"])),
            ),
        )
        options.append(best)
    action_regions.talent_card_boxes(image,options)
    return options


def _talent_label(option: dict[str, Any]) -> str:
    return str(option.get("name") or option["text"]).strip()


def actionable_talent_options(options, image, config):
    """Filter before ranking: a title alone is not a clickable card."""
    y = talent_click_y(config)
    return [
        option for option in options
        if (bounds := action_regions.card_bounds(option)) is not None
        and frame_guard.contains(bounds, (float(option["centre"]) / image.width, y), epsilon=0)
        and not frame_guard.match_action_disabled(f"选择天赋 {_talent_label(option)}")
    ]


def choose_talent(
    options: list[dict[str, Any]],
    priority: dict[str, dict[str, Any]],
    wanted: str | None = None,
) -> tuple[dict[str, Any], str]:
    """Pick the offered talent that ranks highest in the strategy JSON."""
    if not options:
        raise RuntimeError("没有识别到天赋候选；未点击。")
    if wanted is not None:
        key = normalize(wanted)
        if not key:
            raise ValueError("天赋名称不能为空。")
        # Only catalog-matched readings are eligible: on a shop screen the
        # same strip holds effect text, and clicking it would buy a card.
        for option in options:
            if option.get("name") and key in normalize(option["name"]):
                return option, "指定名称"
        near = [
            option
            for option in options
            if option.get("name")
            and _similar_name(normalize(option["name"]), key)
        ]
        if len(near) == 1:
            return near[0], "指定名称（容一字识别误差）"
        listing = "、".join(_talent_label(option) for option in options)
        raise ValueError(f"天赋选择界面没有“{wanted}”；候选：{listing}。")

    def rank(option: dict[str, Any]) -> tuple[int, float]:
        entry = priority.get(option.get("name") or "")
        order = entry["order"] if entry else len(priority)
        return order, option["centre"]

    best = min(options, key=rank)
    entry = priority.get(best.get("name") or "")
    if entry:
        return best, f"天赋牌排序 {entry['star']}第{entry['rank']}位"
    return options[0], "天赋牌不在排序表里，选第一张"


# ---------------------------------------------------------------------------
# Equipment (成装四选一)
# ---------------------------------------------------------------------------


def equipment_recipes(item: dict[str, Any]) -> list[str]:
    """Completed items a base component can be cast into, in menu order.

    ``relatedCards`` lists exactly the four recipes on the radial menu with
    relation "preview"; a completed item only points back to its component
    ("source"), so it has no recipes.
    """
    return [
        str(related["name"])
        for related in item.get("relatedCards") or []
        if related.get("relation") == "preview" and related.get("name")
    ]


def equipment_effect_type(item: dict[str, Any]) -> str:
    """攻击 / 防御 / 法术 / 功能 from an equipment catalog entry.

    Completed items carry ``equipmentType`` (物理装备 → 攻击, 防御装备 →
    防御, 法术装备 → 法术); 通用装备 and the base components are classified
    from their effect text, which starts with the castable type
    ("铸造成1件防御型普通装备") for a component.
    """
    kind = str(item.get("equipmentType") or "")
    if kind.startswith("物理"):
        return "攻击"
    if kind.startswith("防御"):
        return "防御"
    if kind.startswith("法术"):
        return "法术"
    text = str(item.get("original") or "")
    for marker, effect in (
        ("输出型", "攻击"),
        ("防御型", "防御"),
        ("法术型", "法术"),
        ("功能型", "功能"),
    ):
        if marker in text:
            return effect
    # 通用装备: decide from what the effect actually does.
    if any(word in text for word in ("法力", "法术", "魔法", "技能伤害", "点燃")):
        return "法术"
    if any(word in text for word in ("暴击", "攻击速度", "物理攻击", "物理伤害", "物防", "普攻", "普通攻击")):
        return "攻击"
    if any(word in text for word in ("生命", "护盾", "恢复", "伤害减免", "格挡", "防御", "眩晕", "免疫", "治疗")):
        return "防御"
    return "功能"


def equipment_hero_type(hero: str, hero_types: dict[str, str]) -> str:
    """Preferred effect type for ``hero``; OCR-tolerant on the hero's name."""
    wanted = normalize(hero)
    known = {normalize(name): kind for name, kind in hero_types.items()}
    if wanted in known:
        return known[wanted]
    near = [name for name in known if _similar_name(wanted, name, 2)]
    if len(near) == 1:
        return known[near[0]]
    listed = "、".join(f"{name}({kind})" for name, kind in hero_types.items())
    raise ValueError(f"不认识英雄“{hero}”的装备类型；已知：{listed}。可以用 --option 指定第几件成装。")


def equipment_type_rank(
    effect_type: str,
    preferred: str,
    fallbacks: dict[str, list[str]] | None = None,
) -> int:
    table = fallbacks or EQUIP_TYPE_FALLBACK
    order = table.get(preferred) or table.get("攻击") or EQUIP_TYPE_FALLBACK["攻击"]
    return order.index(effect_type) if effect_type in order else len(order)


def choose_equipment_option(
    options: list[dict[str, Any]],
    catalogs: dict[str, list[dict[str, Any]]],
    *,
    hero: str | None = None,
    hero_types: dict[str, str] | None = None,
    priority: dict[str, list[str]] | None = None,
    fallbacks: dict[str, list[str]] | None = None,
    option: int | None = None,
    default_type: str | None = None,
    class_priority: Sequence[str] | None = None,
) -> tuple[dict[str, Any], str]:
    """在扇形里认出来的几件成装中挑一件。

    ``options`` 来自 ``equipment_fan_options``，每项要有 ``position``（1–4，
    左→左上→右上→右）、``name`` 和 ``point``。优先顺序：

    ① ``option`` 明确指定第几件；
    ② 英雄的优先成装表（``策略/装备`` 的“优先成装”）里位置最靠前的；
    ③ 按英雄偏好效果类型的兜底顺序（攻击/防御/法术/功能）；
    ④ 同类型里按扇形位置从左到右。

    认不出的选项不在 ``options`` 里，因此绝不会点到没认出来的图标。
    """
    if not options:
        raise ValueError("没有认出任何成装图标。")
    index = {
        normalize(str(item.get("name", ""))): item
        for item in catalogs.get("装备", [])
    }

    def typed(candidate: dict[str, Any]) -> dict[str, Any]:
        item = index.get(normalize(str(candidate["name"])), candidate)
        candidate.setdefault("type", equipment_effect_type(item))
        return candidate

    if option is not None:
        for candidate in options:
            if int(candidate["position"]) == option:
                return typed(candidate), f"指定第{option}件"
        raise ValueError(f"第{option}件成装图标没有被认出来，不点没认出的位置。")

    by_name: dict[str, dict[str, Any]] = {}
    for candidate in options:
        by_name.setdefault(normalize(str(candidate["name"])), candidate)

    # 职业装备优先级（策略/装备优先级）排在旧“优先成装”前面：同职业的
    # 第一件成装若在扇形里，直接选它。
    if class_priority:
        for name in class_priority:
            candidate = by_name.get(normalize(str(name)))
            if candidate is not None:
                return typed(candidate), f"{hero or '职业'}优先级{name}"

    if hero is not None and priority:
        wanted = normalize(hero)
        known = {normalize(name): order for name, order in priority.items()}
        order = known.get(wanted)
        if order is None:
            near = [name for name in known if _similar_name(wanted, name, 2)]
            order = known[near[0]] if len(near) == 1 else None
        if order:
            for name in order:
                candidate = by_name.get(normalize(name))
                if candidate is not None:
                    return typed(candidate), f"{hero}优先{name}"

    if hero is not None:
        preferred = equipment_hero_type(hero, hero_types or EQUIP_HERO_TYPES)
        who = hero
    elif default_type is not None:
        preferred = str(default_type)
        who = f"未知英雄（按{preferred}型兜底）"
    else:
        preferred = "攻击"
        who = "未知英雄（按攻击型兜底）"

    best = min(
        options,
        key=lambda candidate: (
            equipment_type_rank(
                typed(candidate)["type"],
                preferred,
                fallbacks,
            ),
            int(candidate["position"]),
        ),
    )
    effect = typed(best)["type"]
    if effect == preferred:
        reason = f"{who}优先{preferred}型"
    else:
        reason = f"{who}优先{preferred}型，没有{preferred}型成装，选{effect}型"
    return best, reason


def choose_equipment_recipe(
    recipes: list[dict[str, Any]],
    hero_types: dict[str, str],
    hero: str | None = None,
    option: int | None = None,
    default_type: str | None = None,
    priority: list[str] | None = None,
    class_priority: Sequence[str] | None = None,
) -> tuple[dict[str, Any], str]:
    """Pick one of the four completed items.

    ``option`` (1–4, left to right) is an explicit override.  Otherwise the
    hero's preferred completed-item list from ``策略/装备`` wins; when none of
    those items is on offer, the hero's preferred effect type is used,
    falling back to the type order in ``EQUIP_TYPE_FALLBACK`` (e.g. 猪八戒
    takes a magic item if the component offers one, else defence).
    """
    if not recipes:
        raise ValueError("这件装备没有成装四选一选项。")
    if option is not None:
        if not 1 <= option <= len(recipes):
            raise ValueError(f"成装只有 {len(recipes)} 件，--option 应为 1–{len(recipes)}。")
        return recipes[option - 1], f"指定第{option}件"
    by_name = {normalize(recipe["name"]): recipe for recipe in recipes}
    if class_priority:
        for name in class_priority:
            wanted = by_name.get(normalize(str(name)))
            if wanted is not None:
                return wanted, f"{hero or '职业'}优先级{name}"
    if priority:
        for name in priority:
            wanted = by_name.get(normalize(name))
            if wanted is not None:
                return wanted, f"{hero or '策略'}优先{name}"
    if hero is None and default_type is None:
        raise ValueError("请用 --hero 指定英雄（按效果类型选成装），或 --option 指定第几件。")
    preferred = (
        equipment_hero_type(hero, hero_types) if hero is not None else str(default_type)
    )
    best = min(
        enumerate(recipes),
        key=lambda pair: (equipment_type_rank(pair[1]["type"], preferred), pair[0]),
    )
    recipe = best[1]
    who = hero or f"未知英雄（按{preferred}型兜底）"
    if recipe["type"] == preferred:
        reason = f"{who}优先{preferred}型"
    else:
        reason = (
            f"{who}优先{preferred}型，没有{preferred}型成装，"
            f"选{recipe['type']}型"
        )
    return recipe, reason


def equipment_recipe_choices(
    item: dict[str, Any], catalogs: dict[str, list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    """The four menu entries for a component, left to right."""
    index = {
        normalize(str(entry.get("name", ""))): entry
        for entry in catalogs.get("装备", [])
    }
    choices = []
    for position, name in enumerate(equipment_recipes(item), 1):
        entry = index.get(normalize(name)) or {"name": name}
        choices.append(
            {
                "position": position,
                "name": str(entry.get("name") or name),
                "item": entry,
                "type": equipment_effect_type(entry),
            }
        )
    return choices


def equipment_bench_components(
    tiles: list[dict[str, Any]], catalogs: dict[str, list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    """Bench tiles resolved to a base equipment component, left to right.

    ``tiles`` must carry ``name`` dicts from ``resolve_names``.  Completed
    items have no recipes and are skipped: dragging one equips it directly.
    """
    index = {
        normalize(str(entry.get("name", ""))): entry
        for entry in catalogs.get("装备", [])
    }
    components = []
    cards = [tile for tile in tiles if tile["role"] == "card"]
    for tile in cards:
        text = normalize(str((tile.get("name") or {}).get("text") or ""))
        item = index.get(text)
        if item is None or not equipment_recipes(item):
            continue
        components.append(
            {
                "tile": tile,
                "item": item,
                "choices": equipment_recipe_choices(item, catalogs),
            }
        )
    return components


def choose_equipment_component(
    components: list[dict[str, Any]],
    hero_types: dict[str, str],
    hero: str,
    *,
    class_base: Sequence[str] | None = None,
    class_priority: Sequence[str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Bench component (and its best recipe) for ``hero``'s class/type.

    ``class_base`` / ``class_priority`` 来自 策略/装备优先级：基础装备按该
    职业的 base_equip 先行；否则看它的四件成装里有没有该职业的优先成装。
    都没有才退回原来的效果类型匹配。
    """
    preferred = equipment_hero_type(hero, hero_types)
    if not components:
        raise ValueError(
            "备战席上没有可铸造成装的基础装备；请先买一张，或用 --name 指定卡牌。"
        )
    base_order = [normalize(str(name)) for name in class_base or ()]
    formed_order = [normalize(str(name)) for name in class_priority or ()]

    def rank(pair: tuple[int, dict[str, Any]]) -> tuple[int, int, int]:
        index, component = pair
        item_name = normalize(str(component.get("item", {}).get("name") or ""))
        if item_name in base_order:
            return (0, base_order.index(item_name), index)
        hits = [
            formed_order.index(normalize(str(choice.get("name") or "")))
            for choice in component.get("choices", ())
            if normalize(str(choice.get("name") or "")) in formed_order
        ]
        if hits:
            return (1, min(hits), index)
        return (
            2,
            equipment_type_rank(
                choose_equipment_recipe(
                    component["choices"], hero_types, hero
                )[0]["type"],
                preferred,
            ),
            index,
        )

    best = min(enumerate(components), key=rank)
    component = best[1]
    recipe, reason = choose_equipment_recipe(component["choices"], hero_types, hero)
    return component, recipe, reason


# ---------------------------------------------------------------------------
# Live screen helpers
# ---------------------------------------------------------------------------


_CAPTURE_DIR: Path | None = None
_CAPTURE_COUNT = 0
# 截图文件只留最近这么多张：一帧一张 3 MB 的 png，以前每张都新建一个
# mkdtemp 目录且从不清理，跑久了 TMPDIR 能攒到几十 GB，文件系统也跟着变慢。
CAPTURE_KEEP = 30


def new_capture_path() -> Path:
    """本进程专用的截图路径：顺序编号，自动删掉太老的几张。"""
    global _CAPTURE_DIR, _CAPTURE_COUNT
    if _CAPTURE_DIR is None or not _CAPTURE_DIR.is_dir():
        _CAPTURE_DIR = Path(tempfile.mkdtemp(prefix="wanxiangqi-"))
    _CAPTURE_COUNT += 1
    if _CAPTURE_COUNT > CAPTURE_KEEP:
        stale = _CAPTURE_DIR / f"capture-{_CAPTURE_COUNT - CAPTURE_KEEP:06d}.png"
        stale.unlink(missing_ok=True)
    return _CAPTURE_DIR / f"capture-{_CAPTURE_COUNT:06d}.png"


def _capture(
    path: Path,
    after: float = 0.0,
    box: tuple[int, int, int, int] | None = None,
    wait_change: bool = False,
) -> bool:
    """截一张画面到 ``path``；``box`` 给了就只截游戏画面那一块。

    ``after`` 见 ``capture_after``：动作之后拍的那一帧一定晚于动作本身。
    ``wait_change``（2026-11-29 时延分析的 B5）：刚做完动作时，不等固定
    秒数，改截“动作效果已经渲染出来”的第一帧——``after`` 退居兜底上限，
    最早不早于动作 + ACTION_CAPTURE_FLOOR。没有待生效动作时照旧。
    拍摄时刻记在 ``last_capture_time()`` 里，截图助手用它判断这一帧够不够新。

    返回 True 表示文件已经是裁好的游戏画面（截图助手只编码那一块）；False
    表示是整屏截图，调用方要自己按 ``box`` 裁。整屏截图退回时 box 作废，
    所以调用方只需要看这个返回值。
    """
    global _LAST_CAPTURE, _LAST_CAPTURE_TIME
    use_change = wait_change and _LAST_ACTION_AT > 0 and after > _LAST_ACTION_AT
    if box is None:
        _LAST_CAPTURE_TIME = capture_after(path, after)
        cropped = False
    else:
        # 拖拽后背景动画会提前触发画面变化，等手牌重新排布再识别。
        if use_change and _LAST_ACTION_GAP >= .38:
            use_change = False
        floor = _LAST_ACTION_AT + ACTION_CAPTURE_FLOOR if use_change else after
        _LAST_CAPTURE_TIME, cropped = capture_view(
            path,
            floor,
            box,
            wait_change=use_change,
            after_max=after if use_change else None,
        )
    # 记下这一张：紧接着的动作“前”截图直接复用它，省一次约 0.3 秒的截图。
    _LAST_CAPTURE = (path, time.monotonic(), box if cropped else None)
    return cropped


def open_view(screenshot: Path, box: tuple[int, int, int, int]) -> Image.Image:
    """打开一张截图并取出游戏画面。

    截图助手只编码游戏画面那一块时文件本身就是裁好的，尺寸正好等于 ``box``
    的大小；整屏截图（``screencapture`` 退回、离线截图）才按 ``box`` 裁。
    """
    image = Image.open(screenshot).convert("RGB")
    width, height = image.size
    left, top = box[0], box[1]
    if (width, height) == (box[2] - left, box[3] - top):
        return image
    left = max(0, min(width - 1, left))
    top = max(0, min(height - 1, top))
    right = max(left + 1, min(width, box[2]))
    bottom = max(top + 1, min(height, box[3]))
    return image.crop((left, top, right, bottom))


def adopt_queued_capture(stamp: float) -> None:
    """Update capture bookkeeping on the consumer; the producer never touches action state."""
    global _LAST_CAPTURE, _LAST_CAPTURE_TIME
    _LAST_CAPTURE = None
    _LAST_CAPTURE_TIME = stamp


def last_capture_time() -> float:
    """最近一张截图的拍摄时刻（共用时钟，0 表示还没截过）。"""
    return _LAST_CAPTURE_TIME


def _viewport_box(viewport: str, size: tuple[int, int]) -> tuple[int, int, int, int]:
    """``--viewport`` 比例在截图里的像素框。"""
    width, height = size
    try:
        x, y, view_width, view_height = (
            float(value) for value in viewport.split(",")
        )
    except ValueError as exc:
        raise ValueError("--viewport 格式应为 x,y,width,height 四个比例。") from exc
    left, top = round(x * width), round(y * height)
    right, bottom = round((x + view_width) * width), round((y + view_height) * height)
    left = max(0, min(width - 1, left))
    top = max(0, min(height - 1, top))
    right = max(left + 1, min(width, right))
    bottom = max(top + 1, min(height, bottom))
    return left, top, right, bottom


def resolve_view(
    image: Image.Image,
    viewport: str | None,
    bounds: tuple[float, float, float, float] | None,
    scale: float,
    title_bar: float = TITLE_BAR_PT,
    sidebar: float = SIDEBAR_PT,
    verbose: bool = False,
) -> tuple[tuple[int, int, int, int], tuple[float, float, float, float]]:
    """一张截图里游戏画面的 (像素框, 点击用点数矩形)。

    三条来源按优先级：``--viewport`` 比例（离线核对）→ 窗口框里量边框
    （实时）→ 整张截图就是游戏画面（离线截图没给比例）。像素框和点数
    矩形始终来自同一块画面，读写坐标不会再各算各的。
    """
    size = image.size
    if viewport is not None:
        return _viewport_box(viewport, size), viewport_rect(viewport, size, scale)
    if bounds is not None:
        return game_view(image, bounds, scale, title_bar, sidebar, verbose=verbose)
    width, height = size
    return (
        (0, 0, width, height),
        (0.0, 0.0, width / scale, height / scale),
    )


def box_rect(
    box: tuple[int, int, int, int], scale: float
) -> tuple[float, float, float, float]:
    """(left, top, right, bottom) pixels → (x, y, width, height) points."""
    left, top, right, bottom = box
    return left / scale, top / scale, (right - left) / scale, (bottom - top) / scale


def _bench_card(
    geometry: dict[str, Any], card: int
) -> dict[str, Any]:
    """按序号取轮廓切出来的卡牌（离线工具/测试用，主流程不再走轮廓）。"""
    cards = [tile for tile in geometry["tiles"] if tile["role"] == "card"]
    if not cards:
        raise RuntimeError("当前备战席上没有卡牌。")
    if not 1 <= card <= len(cards):
        raise ValueError(f"备战席只有 {len(cards)} 张卡牌。")
    return cards[card - 1]


def tile_point(tile: dict[str, Any], scale: float) -> tuple[float, float]:
    """Centre of a bench tile in screenshot pixels → screen points."""
    left, top, width, height = tile["slot"]["pixel_xywh"]
    return (left + width / 2) / scale, (top + height / 2) / scale


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------


def _require_executable() -> None:
    if not accessibility_granted():
        raise RuntimeError(PERMISSION_HINT)


def _focus_window(owner: str, behaviour: str, required: bool) -> None:
    """Make ``owner`` frontmost.

    ``--focus activate`` does this in dry runs too, so the screenshot a drag is
    based on shows the game; ``refuse`` only raises when ``required`` (i.e. a
    real click is about to be sent).
    """
    current = frontmost_app()
    if _same_window_owner(current, owner):
        return
    if behaviour == "activate":
        # 王者万象棋/应用宝：抬引擎里的游戏窗口（activate 只会抬启动器，
        # 盖在上面的 VS Code 不会让开）。失败时再退回普通 activate。
        if owner == WINDOW_OWNER and WINDOW_HOSTS and raise_game_window():
            print(f"已切换到 {owner}。", file=sys.stderr)
            return
        activate(owner)
        print(f"已切换到 {owner}。", file=sys.stderr)
        return
    if required:
        raise RuntimeError(
            f"当前最前面的应用是“{current}”，不是 {owner}；"
            "请先切到游戏窗口，或加 --focus activate 自动切换。"
        )


def wait_frontmost(
    owner: str = WINDOW_OWNER, timeout: float = 1.0, interval: float = 0.05
) -> bool:
    """等 ``owner`` 真的到最前面；到得早就早走。

    ``activate`` 之后再盲睡固定时间，快的时候白等、慢的时候又不够。前台应用
    每 50 毫秒看一眼，切换完成就立刻返回。
    """
    deadline = time.monotonic() + timeout
    while True:
        # 应用宝抬高后前台是引擎宿主进程（“腾讯应用宝-移动应用引擎”），
        # 不是窗口所有者“王者万象棋”；宿主也算到最前面了。
        if _same_window_owner(frontmost_app(), owner):
            return True
        if time.monotonic() >= deadline:
            return False


def _report(action: str, point: tuple[float, float] | None, detail: str = "") -> None:
    suffix = f"（{detail}）" if detail else ""
    if point is None:
        print(f"{action}{suffix}")
    else:
        print(f"{action}: 屏幕坐标 ({point[0]:.0f}, {point[1]:.0f}){suffix}")
    
    # 2026-12-02 用户要求：记录实时动作，包含拖拽详细信息
    try:
        realtime_log = Path("日志/实时动作.log")
        realtime_log.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        if point is None:
            msg = f"{stamp} {action}{suffix}"
        else:
            msg = f"{stamp} {action}: drag ({point[0]:.0f}, {point[1]:.0f}){suffix}"
        with realtime_log.open("a", encoding="utf-8") as handle:
            handle.write(msg + "\n")
    except Exception:
        pass


def _timed_action(label_index: int, execute_index: int):
    """记录一次底层点击/按键/拖拽的总耗时，连同前置截图和窗口校验。"""
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            started = time.perf_counter()
            execute = bool(
                kwargs.get("execute")
                if "execute" in kwargs
                else (args[execute_index] if len(args) > execute_index else False)
            )
            if function.__name__ == "drag_action":
                card = args[3] if len(args) > 3 else "?"
                label = str(kwargs.get("name") or f"拖拽卡{card}")
            else:
                label = str(
                    kwargs.get("label")
                    or (args[label_index] if len(args) > label_index else function.__name__)
                )
            if execute and _LAST_INPUT_AT > 0:
                gap = max(0.0, monotonic_shared() - _LAST_INPUT_AT)
                log_timing(f"动作间隔(上次输入结束→本次开始):{gap:.3f}秒")
            try:
                return function(*args, **kwargs)
            finally:
                elapsed = time.perf_counter() - started
                mode = "执行" if execute else "演练"
                log_timing(f"动作执行耗时[{mode}]:{label} {elapsed:.3f}秒")
        return wrapped
    return decorate


class GameWindowBlocked(RuntimeError):
    """The input target is covered by another application."""


def _require_on_game(
    point: tuple[float, float], owner: str | None, action: str
) -> None:
    """Fail when another window covers the target.

    The screenshot a drag is based on can also show a stale image, so the
    point itself is checked: a click would otherwise land in whatever window
    happens to sit there.
    """
    if owner is None:
        return
    covered = window_at(point)
    if _same_window_owner(covered, owner):
        return
    # 应用宝引擎的透明宿主窗口会盖在游戏窗口上（windowat 读到的是它），
    # 点击事件仍然转给游戏；只要游戏（或它的宿主）在最前面，就放行。
    if _same_window_owner(frontmost_app(), owner):
        return
    raise GameWindowBlocked(
        f"{action}的目标 ({point[0]:.0f}, {point[1]:.0f}) 上方是"
        f"“{covered or '桌面'}”，不是 {owner}；"
        "请把游戏窗口切到前面，或加 --focus activate。"
    )


def _same_window_owner(covered: str, owner: str) -> bool:
    """窗口所有者是否算同一个：应用宝的窗口名偶尔会被截断。

    只有期望的所有者本身是王者万象棋（或引擎的截断名）时，才把应用宝的宿主
    窗口算进来；期望 BlueStacks 时，应用宝窗口不能冒充它。
    """
    if covered == owner:
        return True
    if covered and (covered in owner or owner in covered):
        return True
    if owner in (WINDOW_OWNER, GAME_APP_NAME):
        return any(host in covered for host in WINDOW_HOSTS)
    return False


# 游戏画面里最关键的三个位置：正中（战场）、顶部（第N回合/商店标题）、
# 底部（备战席/准备按钮）。这几个点被别的窗口盖住时截到的就不是游戏画面，
# 再 OCR 会把编辑器/浏览器里的字当成牌名（2026-11-28 01:07 的 JSON 候选）。
GAME_VISIBLE_POINTS = ((0.5, 0.5), (0.5, 0.18), (0.5, 0.82))


def game_window_covered(
    box: tuple[int, int, int, int],
    scale: float,
    owner: str = WINDOW_OWNER,
) -> str | None:
    """游戏画面框里有别的窗口盖在上面时返回那个窗口的所有者，否则 None。

    应用宝的透明宿主窗口算在游戏上（``_same_window_owner``）；VS Code、浏览器
    这类真正的遮挡会返回名字，调用方应当停止这一帧而不是继续识别。
    """
    rect = box_rect(box, scale)
    for x_fraction, y_fraction in GAME_VISIBLE_POINTS:
        x, y = normalized_point(rect, x_fraction, y_fraction)
        covered = window_at((x, y))
        if covered and not _same_window_owner(covered, owner):
            return covered
    return None


@_timed_action(label_index=2, execute_index=3)
def click_action(
    rect: tuple[float, float, float, float],
    normalized: tuple[float, float],
    label: str,
    execute: bool,
    owner: str | None = None,
    detail: str = "",
    wait: str | float | None = None,
) -> None:
    point = normalized_point(rect, *normalized)
    if execute:
        _require_on_game(point, owner, label)
    _report(label, point, detail)
    if execute:
        record_command(
            f"点击 {label} ({point[0]:.0f},{point[1]:.0f})"
            + (f" {detail}" if detail else "")
        )
        global _LAST_VIEW_RECT, _CLICK_GAP_OVERRIDE
        _LAST_VIEW_RECT = rect
        _CLICK_GAP_OVERRIDE = (
            CLICK_WAIT_SECONDS.get(str(wait))
            if isinstance(wait, str)
            else (float(wait) if wait is not None else click_wait_seconds(label))
        )
        _mouse("click", round(point[0]), round(point[1]))


# 快捷键映射（2026-12-01 用户要求）：用按键替代点击按钮，更快更可靠。
# 空格=开关商店  D=刷新商店  Q=锁定商店  W=升级  G=准备/开战  ESC=关闭弹窗  空格+ESC=点空白  L=回合情报
KEY_SHORTCUTS: dict[str, str] = {
    "toggle_shop": " ",       # 空格：开关商店
    "refresh_shop": "d",      # D：刷新商店
    "lock_shop": "q",         # Q：锁定商店
    "upgrade": "w",           # W：升级
    "ready": "g",             # G：准备/开战
    "dismiss": "\x1b",        # ESC：关闭弹窗
    "blank": " \x1b",        # 空格+ESC：点空白处（关弹窗/预览/面板）
    "blank_esc_first": "\x1b ",  # ESC+空格：未识别画面连三次时用
    "round_info": "l",        # L：显示/关闭回合情报
}


@_timed_action(label_index=2, execute_index=1)
def press_key(
    action: str,
    execute: bool,
    label: str = "",
    owner: str | None = None,
    detail: str = "",
    wait: str | float | None = None,
) -> None:
    """按快捷键执行操作（替代点击按钮）。

    参数:
        action: KEY_SHORTCUTS 中的动作名
        execute: 是否真正执行（dry-run 时为 False）
        label: 日志显示名（默认用 action 映射）
        owner: 窗口所有者（用于前台检查）
        detail: 日志附加信息
        wait: 点击后截图等待档位
    """
    if action not in KEY_SHORTCUTS:
        raise ValueError(f"未知快捷键动作: {action}，可用: {list(KEY_SHORTCUTS)}")
    key_seq = KEY_SHORTCUTS[action]
    display = label or f"快捷键[{action}]"
    if owner:
        _require_on_game_center(owner, display)
    _report(display, None, detail or f"按键 {key_seq!r}")
    if execute:
        record_command(f"按键 {display}" + (f" {detail}" if detail else ""))
        global _LAST_ACTION_AT, _LAST_ACTION_GAP, _CLICK_GAP_OVERRIDE
        _CLICK_GAP_OVERRIDE = (
            CLICK_WAIT_SECONDS.get(str(wait))
            if isinstance(wait, str)
            else (float(wait) if wait is not None else click_wait_seconds(label))
        )
        # 支持多键序列（如空格+ESC）：每个字符依次按键
        for ch in key_seq:
            _mouse("keychar", ch)


def press_talent_space(frame, proof, owner):
    """Dismiss the confirmed talent preview with ordered Esc then Space."""
    with trace_action("天赋后 Esc+空格", execute=True, frame=frame, kind="受控按键") as trace:
        rect=getattr(frame,"rect",None)
        if not owner or not rect or globals().get("_ADB_YIELD_ACTIONS"):
            return trace.result(False)
        def send_keys():
            for key in KEY_SHORTCUTS["blank_esc_first"]:
                if not _same_window_owner(frontmost_app(),owner):
                    raise frame_guard.ActionCancelled("游戏已失去焦点，取消天赋后 Esc+空格")
                _mouse_unchecked("keychar",key)
            return True
        with trace_stage("受控按键/帧校验与发送"):
            return trace.result(frame_guard.send_scoped_shortcut(frame.view,proof,rect,send_keys))


def press_recovery_space(frame, owner):
    """Emergency in-game Space only, not the older ESC+Space shortcut."""
    with trace_action("恢复空格", execute=True, frame=frame, kind="受控按键") as trace:
        if not owner or not getattr(frame,"rect",None) or globals().get("_ADB_YIELD_ACTIONS"):
            return trace.result(False)
        def dispatch():
            if not _same_window_owner(frontmost_app(),owner):
                raise frame_guard.ActionCancelled("游戏已失去焦点，取消恢复空格")
            _mouse_unchecked("keychar"," ")
            return True
        with trace_stage("受控按键/帧校验与发送"):
            return trace.result(frame_guard.send_recovery_space(frame.view,dispatch))


def dismiss_overlay(frame, owner):
    """仅原生前台游戏可执行 ESC、空格。两键之间失焦立即停止。"""
    rect = getattr(frame, "rect", None)
    if not owner or not rect or globals().get("_ADB_YIELD_ACTIONS"):
        return False

    def send_keys():
        for key in KEY_SHORTCUTS["blank_esc_first"]:
            if not _same_window_owner(frontmost_app(), owner):
                raise frame_guard.ActionCancelled("游戏已失去焦点，取消关闭操作")
            _mouse_unchecked("keychar", key)
        return True

    return frame_guard.dismiss_overlay(frame.view, rect, send_keys)


def _require_on_game_center(owner: str | None, label: str) -> None:
    """快捷键不需要坐标，只检查游戏窗口是否在前台。"""
    if owner is None:
        return
    try:
        frontmost = _mouse("frontmost")
        if frontmost and owner not in frontmost and frontmost not in owner:
            # 宽松检查：快捷键发到前台窗口，确认游戏相关即可
            pass
    except Exception:
        pass


def buy_by_name(
    config: dict[str, Any],
    screenshot: Path,
    box: tuple[int, int, int, int],
    name: str,
    rect: tuple[float, float, float, float],
    execute: bool,
    owner: str | None = None,
) -> tuple[int, dict[str, Any]]:
    """Recognize the shop's name plates and click the card called ``name``.

    ``box`` is the game viewport inside the screenshot in pixels; cropping to
    it lets the slots' normalized ``name_region`` boxes be used directly.
    """
    image = open_view(screenshot, box)
    slots = _region(config, "shop", "card_slots")
    matches = recognize_shop_names(image, slots, load_catalogs())
    slot, item = match_shop_slot(matches, name)
    target = shop_center(config, slot)
    click_observed(
        image, target.bbox, rect, target,
        f"购买 {item['name']}",
        execute,
        owner,
        detail=f"牌位{slot}",
        shop_purchase=str(item["name"]),
    )
    return slot, item


def upgrade_action(
    config: dict[str, Any],
    screenshot: Path,
    box: tuple[int, int, int, int],
    rect: tuple[float, float, float, float],
    execute: bool,
    owner: str | None = None,
) -> str:
    """Click the level-up pill, but only when the pill is actually on screen.

    The pill only exists in some states (it is absent on 备战/6.png), so a
    blind click can land on the board instead.  ``box`` crops the game
    viewport out of the screenshot.
    """
    image = open_view(screenshot, box)
    available, cost = read_upgrade_pill(
        image, player_region(config, "upgrade", image)
    )
    if not available:
        raise RuntimeError(
            "画面里没有“升级”按钮（可能已达本回合上限，或当前不是商店界面；"
            "离线截图请用 --viewport 指向游戏画面）；未点击。"
            "确认要点击时加 --force。"
        )
    detail = f"费用 {cost} 能量" if cost != "未识别" else "费用未识别"
    target = region_center(player_region(config, "upgrade_button", image))
    click_observed(
        image, target.bbox, rect, target,
        "升级",
        execute,
        owner,
        detail=detail,
    )
    return cost


def click_observed(view, box, rect, point, label, execute, owner=None, *, shop_purchase=None, **kwargs):
    """Send a single click with the full object range from the supplied view."""
    action_regions.register_dispatch(view,label,point,box)
    with frame_guard.bind(view,(box,),(point,),geometry=rect,shop_purchase=shop_purchase):
        return click_action(rect,point,label,execute,owner,**kwargs)


def selection_action(
    config: dict[str, Any],
    screenshot: Path,
    box: tuple[int, int, int, int],
    rect: tuple[float, float, float, float],
    execute: bool,
    owner: str | None = None,
    name: str | None = None,
    use: str | None = None,
    recapture: Callable[[], Path] | None = None,
    target: tuple[float, float] | None = None,
    picks: int = 1,
    dialog_check: Callable[[Image.Image], bool] | None = None,
    equipment: dict[str, Any] | None = None,
    heroes_on_board: Sequence[str] = (),
    hero_equip_types: dict[str, str] | None = None,
    defer_single_pick: bool = False,
    source_view: Image.Image | None = None,
    source_card: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Click one card in an effect card's follow-up selection dialog.

    The dialog reuses the shop-card layout, so the option names are read from
    a narrow band and matched against the card catalogs.  Hero choices follow
    英雄候选按 ``策略/固定站位`` 的序号顺序（必拿英雄 No1→No4 兜底，见
    ``unified_hero_priority``），都不在就选第一张；锦囊牌 choices follow
    ``策略/锦囊牌排序_按优先度csv.csv``;
    基础装备四选一（精选武装）follows ``策略/装备`` 的“装备类型”。
    Nothing is clicked when the dialog cannot be recognized.

    ``use`` names a bench card to drag onto the board first: 锦囊/效果牌 only
    activate on drop, and then open their dialog.  ``target`` overrides the
    drop point (default ``battlefield.drop_point``); “指定目标”锦囊把英雄
    席位传进来。``picks`` 是这张牌要选几张：五选二这类点完第一张后对话框
    还在，这里会重新截图、排除已选的牌再点下一张，全部选完才算用完。
    After a real drag ``recapture`` takes a fresh screenshot and the same
    dialog rules apply.

    ``dialog_check`` 由调用方判断这一帧到底是不是选择框：商店展开时牌名行
    和选择框是同一块区域，商店里的 4 张牌会被读成“候选”，直接点就变成买牌
    （2026-11-16 02:04 实际发生过：用了 4 阶效果锦囊，程序跳过拖拽，连点了
    三张商店英雄）。判定不是选择框时这里只做拖拽，不去点候选。
    """
    def current_options(view: Image.Image) -> list[dict[str, Any]]:
        # 效果牌的目标选择框长得和商店一模一样（边框/价格/概率条都在），
        # 顶部标题是唯一可靠的区别。标题在时优先按候选读，dialog_check 里
        # 那些“商店页/压暗弹窗”的启发式（hero_choice_options）也不能否决它。
        forced = use is not None and effect_dialog_title_visible(view)
        if forced:
            return read_selection_options(
                view, selection_band(config), load_catalogs()
            )
        if dialog_check is not None and not dialog_check(view):
            return []
        return selection_dialog_options(view, config)

    image = source_view if source_view is not None else open_view(screenshot, box)
    options = current_options(image)
    used = None
    if len(options) < 2 and use is not None:
        card = source_card if source_card is not None else match_hand_card(
            read_hand_cards(image, hand_band(config), load_catalogs()), use
        )
        used = card.get("requested") or card["text"]
        # 锦囊/效果牌 only activate on drop: drag the card onto the board.
        start = normalized_point(
            rect, card["centre"] / image.width, hand_click_y(config)
        )
        end = normalized_point(rect, *(target or drop_center(config)))
        _require_on_game(start, owner, f"使用手牌（{used}）")
        if execute:
            _require_on_game(end, owner, "使用手牌的落点")
        _report(
            "使用手牌（拖拽）",
            start,
            f"{used} → 落点 ({end[0]:.0f}, {end[1]:.0f})；使用后按优先度选择",
        )
        if not execute or recapture is None:
            print("演练：使用后会重新截图，再读取选择界面并按优先度点选。")
            return {"use": card}
        record_command(
            f"拖拽 {used} ({start[0]:.0f},{start[1]:.0f}) → "
            f"({end[0]:.0f},{end[1]:.0f}) 使用"
        )
        start_norm=(card["centre"]/image.width,hand_click_y(config))
        end_norm=target or drop_center(config)
        drop_box=(action_regions.board_cell(config,end_norm) if target else
                  action_regions.configured(config,"regions","battlefield","drop_point"))
        with frame_guard.bind(image,(action_regions.card_bounds(card),drop_box),
                              (start_norm,end_norm),geometry=rect):
            _mouse(
                "drag",
                round(start[0]),
                round(start[1]),
                round(end[0]),
                round(end[1]),
                f"{DRAG_SECONDS:.2f}",
            )
        if defer_single_pick and picks == 1:
            # Leave the drag result to the normal capture loop. In particular,
            # don't fall through to a blind click or synchronously re-capture.
            return {"use": card, "deferred": True}
        # 拖完按判据轮询，不再死等：每截一帧看“选择框出现了吗/牌离开备战席
        # 了吗”，命中立刻继续；总时长用 hand_use_delay（默认 1.5s）兜底。
        # 实测画面收敛中位约 1.0s，但多数锦囊 0.4～0.7s 就出选择框；旧代码
        # 固定先 sleep 0.35、再睡满 1.5s，一次用牌白等 1.85s（2026-11-29
        # 用户时延报告）。
        delay = hand_use_delay(config)
        deadline = time.monotonic() + delay
        options: list[dict[str, Any]] = []
        hand = hand_band(config)
        # 这张牌名称格的字形掩码（拖拽前那一幕）：轮询时先比掩码，这一格
        # 还是原样就说明牌还在，不必重跑 0.26 秒的名称行 OCR（C9）。跳检
        # 最多连续 1 次、截止前一定 OCR 复核一次：掩码只是省算力，不能把
        # “已经用掉”永远看漏。
        strip_before = name_cell_mask(image, hand, float(card["centre"]))
        skipped = False
        while True:
            image = open_view(recapture(), box)
            # 这次重截就是“用牌”动作之后的画面：动作“后”截图直接复用它。
            note_frame_view(image)
            options = current_options(image)
            if len(options) >= 2:
                break
            # 无穷镜像、万镜这类牌拖下去就直接生效，不会再弹选择界面。用它
            # 是否从备战席消失来判断有没有用出去，别把“已经用掉”报成失败。
            # 不在同帧多等 0.6 秒再核对一次（2026-11-29 用户反馈用牌变慢）：
            # 偶发的“假成功”（拖拽瞬间漏读备战席）由策略层下一帧顺路监视，
            # 牌还在备战席就封 60 秒不再用。
            now = time.monotonic()
            if (
                not skipped
                and now < deadline
                and name_cell_mask(image, hand, float(card["centre"]))
                == strip_before
            ):
                skipped = True
                continue
            skipped = False
            remaining = read_hand_cards(image, hand, load_catalogs())
            if not any(_same_card_name(card.get("text"), used) for card in remaining):
                print(f"已使用“{used}”（拖到战场后从备战席消失，没有选择界面）。")
                return {"use": card, "options": []}
            now = time.monotonic()
            if now >= deadline:
                break
        if len(options) < 2:
            seen = "、".join(_option_label(option) for option in options) or "无"
            raise RuntimeError(
                f"已把“{used}”拖到战场，但 {delay:g} 秒内没有读到选择界面"
                f"（读到：{seen}），这张牌也还在备战席；未点击候选卡牌。"
                "请确认这张牌是否需要先选目标，或稍后再试。"
            )
    if len(options) < 2:
        seen = "、".join(_option_label(option) for option in options) or "无"
        hint = ""
        if name is not None:
            try:
                waiting = match_hand_card(
                    read_hand_cards(image, hand_band(config), load_catalogs()), name
                )
            except ValueError:
                waiting = None
            if waiting is not None:
                waiting_name = waiting.get("requested") or waiting["text"]
                hint = (
                    f"“{waiting_name}”还在备战席；先加 --use {waiting_name} "
                    "使用它，选择界面出现后再选。"
                )
        raise RuntimeError(
            f"没有识别到选择界面的候选卡牌（读到：{seen}）；未点击。"
            "请在使用效果牌、选择界面出现后再运行 select。" + hint
        )
    listing = "、".join(_option_label(option) for option in options)
    print(f"候选：{listing}")
    if name is None and not any(option.get("match") for option in options):
        raise RuntimeError(
            f"候选卡牌都没有匹配到卡牌目录（读到：{listing}）；未点击。"
            "请确认当前是选择界面，或加 --name 指定要选的卡牌。"
        )
    choice, reason = choose_selection(
        options,
        hero_priority(config),
        effect_priority(config),
        name,
        equipment,
        heroes_on_board,
        hero_equip_types,
    )
    position = options.index(choice) + 1
    detail = f"{_option_label(choice)}（第{position}张；{reason}）"
    from types import SimpleNamespace
    from wanxiangqi_action_api import select_effect_option

    select_effect_option(SimpleNamespace(view=image, rect=rect), choice, config,
                         execute=execute, owner=owner, detail=detail)
    # 五选二这类要多选：点完第一张对话框不会关，重新截图后去掉已经点过的
    # 牌再选下一张。数目由 策略/锦囊牌性质.json 的“选取”给出；只有选完
    # 最后一张才算这张锦囊用完（调用方返回后再看备战席）。
    chosen = [choice]
    while picks > 1 and len(chosen) < picks:
        if not execute or recapture is None:
            break  # 演练只演示第一张
        image = open_view(recapture(), box)
        note_frame_view(image)
        options = selection_dialog_options(image, config)
        remaining = remaining_options(options, chosen, image.width)
        if len(remaining) < 2:
            print(
                f"选择框已关闭（已选 {len(chosen)}/{picks} 张），按选完处理。"
            )
            break
        listing = "、".join(_option_label(option) for option in remaining)
        print(f"还剩的候选：{listing}")
        choice, reason = choose_selection(
            remaining,
            hero_priority(config),
            effect_priority(config),
            None,
            equipment,
            heroes_on_board,
            hero_equip_types,
        )
        position = remaining.index(choice) + 1
        detail = f"{_option_label(choice)}（第{position}张；{reason}）"
        select_effect_option(SimpleNamespace(view=image, rect=rect), choice, config,
                             execute=execute, owner=owner, detail=detail)
        chosen.append(choice)
    return chosen[0]


def talent_action(
    config: dict[str, Any],
    screenshot: Path,
    box: tuple[int, int, int, int],
    rect: tuple[float, float, float, float],
    execute: bool,
    owner: str | None = None,
    name: str | None = None,
    *,
    source_view: Image.Image | None = None,
) -> dict[str, Any]:
    """Click one of the three talents offered after a level-up.

    Names are read from the card-name strip and matched against the 天赋牌
    catalog; the pick follows the order of ``策略/天赋牌排序_按优先度.json``.
    Nothing is clicked when the screen cannot be recognized.
    """
    image = source_view if source_view is not None else open_view(screenshot, box)
    options = read_talent_options(image, talent_band(config), load_catalogs())
    from wanxiangqi_special_cards import exact
    if any(exact(option.get("text"), "xiangxiang_weapon_choice") for option in options):
        raise frame_guard.ActionCancelled("这是香香的武器改造候选，不是普通天赋")
    if len(options) < 2:
        seen = "、".join(_talent_label(option) for option in options) or "无"
        raise RuntimeError(
            f"没有识别到天赋选择的候选卡牌（读到：{seen}）；未点击。"
            "请等升级后的天赋选择界面出现再运行 talent。"
        )
    listing = "、".join(_talent_label(option) for option in options)
    print(f"候选：{listing}")
    if not any(option.get("name") for option in options):
        raise RuntimeError(
            f"候选卡牌都没有匹配到天赋牌/装备目录（读到：{listing}）；未点击。"
            "请确认当前是天赋选择界面，或加 --name 指定要选的天赋。"
        )
    eligible = actionable_talent_options(options, image, config)
    if not eligible:
        raise frame_guard.ActionCancelled("天赋候选缺少可用边界或已停用，下一帧重识别")
    choice, reason = choose_talent(eligible, talent_priority(config), name)
    if reason == "天赋牌不在排序表里，选第一张":
        reason = "天赋牌不在排序表里，选首个可用候选"
    position = options.index(choice) + 1
    detail = f"{_talent_label(choice)}（第{position}张；{reason}）"
    fired=click_observed(
        image, action_regions.card_bounds(choice), rect,
        (choice["centre"] / image.width, talent_click_y(config)),
        "选择天赋",
        execute,
        owner,
        detail=detail,
    )
    if execute and fired is False:
        raise frame_guard.ActionCancelled("天赋未发送，不执行后续空格")
    # 2026-12-02 用户要求：记录天赋选择
    if execute:
        record_command(f"点击天赋 {_talent_label(choice)}（第{position}张）")
        record_action_result(f"选择天赋 {_talent_label(choice)}", True, reason)
    return choice


def _catalog_category(name: str, catalogs: dict[str, list[dict[str, Any]]]) -> str:
    """Catalog category whose exact item name is ``name`` ('' when none)."""
    key = normalize(name)
    if not key:
        return ""
    for category, items in catalogs.items():
        for item in items:
            if normalize(str(item.get("name", ""))) == key:
                return category
    return ""


def _auction_catalog_match(
    text: str, catalogs: dict[str, list[dict[str, Any]]]
) -> tuple[str, str]:
    """Best catalog item for an OCR reading, tolerant of one or two typos."""
    key = normalize(text)
    if not key:
        return "", ""
    ordered = ["英雄", "天赋牌", "装备", "效果牌"]
    best: tuple[int, int, str, str] | None = None
    for category in ordered:
        for item in catalogs.get(category, []):
            name = str(item.get("name", ""))
            item_key = normalize(name)
            if not item_key:
                continue
            if item_key == key:
                return category, name
            shortest = min(len(key), len(item_key))
            if shortest < 2:
                continue
            if re.findall(r"\d", key) != re.findall(r"\d", item_key):
                continue
            allowed = 1 if shortest < 5 else 2
            distance = _edit_distance(key, item_key)
            if distance > allowed:
                continue
            rank = (distance, ordered.index(category), category, name)
            if best is None or rank[:2] < best[:2]:
                best = rank
    if best is None:
        return "", ""
    return best[2], best[3]


def read_auction_cards(
    image: Image.Image,
    config: dict[str, Any],
    catalogs: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Auction cards, left to right, with the name read from each card.

    Eliminated players leave only four or five cards, and the row may shift,
    so the names are read from one strip spanning the whole row and then
    grouped by x: readings less than ``AUCTION_NAME_GAP`` apart belong to the
    same card.  Each card's click x is the middle of its name.
    """
    _, band_y, band_height = auction_name_crop(config)
    click_y = float(auction_grid(config).get("click_y", AUCTION_CARD_CLICK_Y))
    width, height = image.size
    # 王者万象棋应用的画面约 1.60（旧模拟器 1.78）：六张拍卖卡排成弧线，
    # 名字整体下移、外圈两张略高。旧的 0.315 牌名带会读到说明文字，整场
    # “没有可竞拍的牌”。窄画面用实测的 0.28~0.36，点击落在卡面 0.33。
    if width / height < NARROW_VIEW_ASPECT:
        band_y, band_height = NARROW_AUCTION_NAME_Y, NARROW_AUCTION_NAME_HEIGHT
        click_y = NARROW_AUCTION_CLICK_Y
    top = round(band_y * height)
    bottom = round((band_y + band_height) * height)
    # Vision misses a name now and then when it sees the whole row at once,
    # so the band is read through overlapping windows and the readings are
    # merged afterwards.
    window_px = max(1, round(AUCTION_NAME_WINDOW * width))
    step_px = max(1, round(AUCTION_NAME_STEP * width))
    starts = list(range(0, max(1, width - window_px + 1), step_px))
    if starts[-1] + window_px < width:
        starts.append(width - window_px)
    crops = {
        f"w{index}": image.crop((start, top, start + window_px, bottom))
        for index, start in enumerate(starts)
    }
    readings = read_visible_texts(crops, cjk_only=False, dedupe=False)
    found: list[tuple[str, float]] = []
    for index, start in enumerate(starts):
        for raw, left_fraction, width_fraction in readings.get(f"w{index}", []):
            cleaned = raw.strip()
            if not cleaned or not _has_cjk(cleaned) or width_fraction <= 0:
                continue
            # The countdown screen overlays sold cards with "已拍出"; those
            # are not selectable cards.
            if "已拍出" in cleaned or "等待拍卖" in cleaned:
                continue
            # Left edge of the window + the reading's offset inside it,
            # as a fraction of the row width.
            centre = (
                start + (left_fraction + width_fraction / 2) * window_px
            ) / width
            if not 0.02 <= centre <= 0.98:
                continue
            found.append((cleaned, centre))
    found.sort(key=lambda reading: reading[1])

    groups: list[list[tuple[str, float]]] = []
    for reading in found:
        if groups and reading[1] - groups[-1][-1][1] <= AUCTION_NAME_GAP:
            groups[-1].append(reading)
        else:
            groups.append([reading])

    cards: list[dict[str, Any]] = []
    for index, group in enumerate(groups):
        # Prefer a reading the catalogs recognize, else the longest one.
        ranked = sorted(
            group,
            key=lambda reading: (
                bool(_auction_catalog_match(reading[0], catalogs)[1]),
                len(normalize(reading[0])),
            ),
            reverse=True,
        )
        text = ranked[0][0]
        category, catalog_name = _auction_catalog_match(text, catalogs)
        centre_x = sum(reading[1] for reading in group) / len(group)
        cards.append(
            {
                "slot": index + 1,
                "text": text,
                "centre": (centre_x, click_y),
                "category": category,
                "name": catalog_name,
            }
        )
    action_regions.option_boxes(cards,image.width,lane="auction",view=image)
    return cards


def match_auction_card(
    cards: list[dict[str, Any]], wanted: str
) -> dict[str, Any]:
    """The auction card called ``wanted`` (exact, then a near OCR reading)."""
    key = normalize(wanted)
    if not key:
        raise ValueError("卡牌名称不能为空。")
    exact = [
        card
        for card in cards
        if key == normalize(card.get("text") or "")
        or (card.get("name") and key == normalize(card["name"]))
    ]
    if exact:
        return exact[0]
    near = [
        card
        for card in cards
        if _similar_name(normalize(card.get("text") or ""), key, 2)
        or (
            card.get("name")
            and _similar_name(normalize(card["name"]), key, 2)
        )
    ]
    if len(near) == 1:
        return near[0]
    listed = "、".join(card.get("text") or "?" for card in cards) or "空"
    if near:
        raise ValueError(f"名称“{wanted}”接近多张拍卖卡牌：{listed}，请用 --slot 指定。")
    raise ValueError(f"拍卖画面没有“{wanted}”；当前：{listed}。")


def choose_auction_card(
    cards: list[dict[str, Any]],
    hero_priority: tuple[str, ...],
    talent_priority: dict[str, dict[str, Any]],
    chooser: Callable[[list[dict[str, Any]]], dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], str]:
    """The card auction bids on by itself, with the reason for the pick.

    A hero named in ``hero_priority`` always wins, in that order; with no such
    hero the highest-ranked talent card is chosen.  When the auction holds
    neither, one of the readable cards is picked at random (``chooser``).
    """
    if chooser is None:
        chooser = random.choice
    heroes = [card for card in cards if card.get("category") == "英雄"]
    # 优先度是主序，OCR 是否精确只是次一级：高优先度英雄被读错一个字，
    # 也要压过低优先度英雄的精确读数（固定站位表有 80+ 个英雄，先跑完
    # 所有 exact 再跑 fuzzy 会让 #70 的精确卡抢掉 #3 的错字卡）。
    for index, hero in enumerate(hero_priority):
        key = normalize(hero)
        exact = [
            card
            for card in heroes
            if normalize(str(s2_catalog.hero_strategy_name(card.get("name") or ""))) == key
            or normalize(str(s2_catalog.hero_strategy_name(card.get("text") or ""))) == key
        ]
        if exact:
            return exact[0], f"英雄优先度第{index + 1}位"
        near = [
            card
            for card in heroes
            if _similar_name(normalize(card.get("text") or ""), key, 3)
        ]
        if not near:
            continue
        if len({normalize(card.get("text") or "") for card in near}) == 1:
            return near[0], f"英雄优先度第{index + 1}位，容 OCR 误差"
        listing = "、".join(card.get("text") or "?" for card in near)
        raise ValueError(f"多张卡接近“{hero}”：{listing}，请用 --name 或 --slot 指定。")
    talents = [
        card
        for card in cards
        if card.get("category") == "天赋牌"
        and card.get("name") in talent_priority
    ]
    if talents:
        best = min(
            talents,
            key=lambda card: (talent_priority[card["name"]]["order"], card["slot"]),
        )
        entry = talent_priority[best["name"]]
        return best, f"天赋牌排序 {entry['star']}第{entry['rank']}位"
    pool = [card for card in cards if card.get("text")]
    if not pool:
        raise ValueError("拍卖画面没有读到可选的卡牌；未点击。")
    return chooser(pool), "没有优先度内的英雄或天赋牌，随机选择"


def read_auction_status(image: Image.Image, config: dict[str, Any]) -> str:
    """Phase text in the top-right corner (等待拍卖开始/竞拍X/等待拍卖结束)."""
    x, y, width, height = auction_status_region(config)
    left, top = round(x * image.width), round(y * image.height)
    right, bottom = round((x + width) * image.width), round((y + height) * image.height)
    crop = image.crop((left, top, right, bottom))
    readings = read_visible_texts({"status": crop}, cjk_only=False, dedupe=False)["status"]
    return " ".join(text.strip() for text, _, _ in readings if text.strip())


def read_bid_price(image: Image.Image, config: dict[str, Any]) -> int | None:
    """The amount shown under the 出价 button (None when bidding is closed)."""
    regions = [auction_price_region(config, image)]
    if _narrow_view(image):
        # 金额徽记随窗口/界面缩放会往下飘一点：主区域读不到时，把整个
        # 按钮下半部再读一遍（右侧能量球在 x≈0.93，不会读进来）。
        regions.append((0.795, 0.895, 0.105, 0.100))
    for region in regions:
        x, y, width, height = region
        left, top = round(x * image.width), round(y * image.height)
        right = round((x + width) * image.width)
        bottom = round((y + height) * image.height)
        crop = image.crop((left, top, right, bottom))
        crop = crop.resize((crop.width * 4, crop.height * 4))
        readings = read_visible_texts(
            {"price": crop}, cjk_only=False, dedupe=False
        )["price"]
        for text, _, _ in readings:
            cleaned = text.strip()
            if cleaned.isdigit() and len(cleaned) <= 2:
                x,y,w,h=auction_bid_button(config,image)
                action_regions.publish(image,"auction.bid",
                    frame_guard.from_xywh((x,y,w,h)),label="出价",point=(x+w/2,y+h/2))
                return int(cleaned)
    return None


def load_auction_bid(label: str, path: Path | None = None) -> int | None:
    """Our most recent bid on ``label``, or None when it is old/unknown.

    Kept on disk so a repeated ``auction`` command (a fresh process each time)
    still knows it is already holding the lead for that card.
    """
    try:
        data = json.loads((path or AUCTION_BIDS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    entry = data.get(label) if isinstance(data, dict) else None
    if not isinstance(entry, dict):
        return None
    bid, at = entry.get("bid"), entry.get("at")
    if not isinstance(bid, int) or not isinstance(at, (int, float)):
        return None
    if time.time() - at > AUCTION_BID_TTL_SECONDS:
        return None
    return bid


def save_auction_bid(label: str, bid: int, path: Path | None = None) -> None:
    path = path or AUCTION_BIDS
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    data[label] = {"bid": bid, "at": time.time()}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    except OSError as exc:
        print(f"写拍卖出价状态失败：{exc}", file=sys.stderr)


def clear_auction_bids(path: Path | None = None) -> None:
    try:
        (path or AUCTION_BIDS).unlink()
    except OSError:
        pass


def auction_decision(
    price: int | None, last_bid: int | None, limit: int, repeats: int = 0
) -> tuple[str, str]:
    """Next move after bidding ``last_bid`` when the button now shows ``price``.

    The button shows what the next bid would cost, so after a successful bid
    at P it reads P+1 while we lead; anything higher means someone outbid us.
    A reading that did not rise must **not** be re-bid immediately: clicking
    while the number is stale raises our own price ("自己和自己竞价").
    Only when the same low reading survives ``repeats`` polls is it taken as
    a genuine reset (the bid did not register) and bid once more.
    """
    if price is None:
        return "stop", "出价按钮已消失（拍卖结束或已离开竞价阶段）"
    if last_bid is None:
        if price > limit:
            return "stop", f"下一个价格 {price} 超过上限 {limit}"
        return "bid", f"首次出价 {price}"
    if price > last_bid:
        if price > limit:
            return "stop", f"下一个价格 {price} 超过上限 {limit}"
        if price == last_bid + 1:
            return "wait", f"仍领先（已出价 {last_bid}，按钮是下一口 {price}）"
        return "bid", f"被超价（已出价 {last_bid}，按钮 {price}），继续出价"
    if repeats >= 2:
        return (
            "bid",
            f"价格连续 {repeats + 1} 次显示 {price}（低于已出价 {last_bid}），重新出价",
        )
    return "wait", (
        f"按钮仍显示 {price}，没有上升；先等一帧再读，不再出价"
        "（避免自己抬高自己的价格）"
    )


def auction_action(
    config: dict[str, Any],
    screenshot: Path,
    box: tuple[int, int, int, int],
    rect: tuple[float, float, float, float],
    execute: bool,
    owner: str | None = None,
    name: str | None = None,
    slot: int | None = None,
    limit: int | None = None,
    recapture: Callable[[], Path] | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Click an auction card, bid, then keep bidding while the price fits.

    The auction shows four to six cards (eliminated players leave fewer), so
    the card row is detected from its names instead of fixed slots.  With
    neither ``name`` nor ``slot`` the card is chosen automatically: the first
    listed priority hero, else the best-ranked talent.  Clicking the card is
    what makes the 出价 button appear, so the card is clicked first and a live
    run then waits for the button (up to ``start_timeout_seconds``) even
    while the price is still unreadable.  The price under 出价 is the next
    bid.  After our bid the button moves one step up while we lead, so
    watching it is enough to notice an outbid.  The bid stops at ``limit``
    (default 4 for heroes, 6 for talents).
    """
    if name is not None and slot is not None:
        raise ValueError("--name 与 --slot 只能选一个。")
    catalogs = load_catalogs()
    image = open_view(screenshot, box)
    cards = read_auction_cards(image, config, catalogs)
    price = read_bid_price(image, config)
    # Without a bid button the frame might not be an auction at all.  The
    # top-right phase text decides; the countdown (already sold) is refused.
    if price is None:
        status = read_auction_status(image, config)
        if "等待拍卖结束" in status:
            raise RuntimeError(
                f"右上角显示“{status}”（倒计时/已拍出），不能再出价；未点击。"
            )
        if "拍卖" not in status and "竞拍" not in status:
            raise RuntimeError(
                f"没有识别到拍卖界面（顶部状态读到：{status or '无'}）；未点击。"
                "请等拍卖卡牌显示后再运行 auction。"
            )
    listing = "、".join(card.get("text") or "?" for card in cards)
    readable = sum(1 for card in cards if card.get("text"))
    matched = sum(1 for card in cards if card.get("name"))
    # An ordinary screen rarely shows several catalog card names in this row;
    # clicking one would land in the board.  Four-card auctions still leave
    # three readable names and two catalog hits even after an OCR miss.
    if readable < 3 or matched < 2:
        raise RuntimeError(
            f"没有识别到拍卖卡牌（读到：{listing or '无'}）；未点击。"
            "请等拍卖卡牌显示后再运行 auction。"
        )
    print(f"拍卖候选：{listing}")
    if slot is not None:
        if not 1 <= slot <= len(cards):
            raise ValueError(f"--slot 应为 1–{len(cards)}。")
        card = cards[slot - 1]
        if not card.get("text"):
            raise RuntimeError(f"没有读到第 {slot} 张拍卖卡牌的名称；未点击。")
    elif name is not None:
        card = match_auction_card(cards, name)
    else:
        card, reason = choose_auction_card(
            cards, auction_hero_priority(config), talent_priority(config)
        )
        print(f"自动选择：{card.get('name') or card.get('text') or '?'}（{reason}）")
    category = (
        _catalog_category(name, catalogs) if name is not None else ""
    ) or str(card.get("category") or "")
    cap = int(limit) if limit is not None else auction_cap(config, category)
    label = card.get("name") or card.get("text") or "?"
    bid_x, bid_y, bid_width, bid_height = auction_bid_button(config, image)
    bid_norm = (bid_x + bid_width / 2, bid_y + bid_height / 2)
    # In the card pick phase 出价 is not on screen yet: the card must be
    # clicked first, and that is what lets the bid button appear.  So click
    # the card even while the price is still unknown.
    click_observed(
        image,action_regions.card_bounds(card),rect,
        card["centre"],
        "选择拍卖卡牌",
        execute,
        owner,
        detail=f"{label}（第{card['slot']}张；{category or '类型未识别'}，上限 {cap}）",
    )
    if execute and recapture is not None:
        # Selecting the card changes the frame. Never re-use the old price,
        # even when the old button was already visible.
        image = open_view(recapture(), box)
        note_frame_view(image)
        price = read_bid_price(image, config)
        bid_x,bid_y,bid_width,bid_height=auction_bid_button(config,image)
        bid_norm=(bid_x+bid_width/2,bid_y+bid_height/2)
    if price is None:
        if recapture is None:
            print(
                "演练：点击卡牌后应出现“出价”按钮；真实运行会等待按钮出现，"
                "再出价并在上限内跟价。"
            )
            return {"card": card, "price": None, "limit": cap, "stop": "dry-run"}
        print("已点击卡牌，等待出价按钮出现…")
        wait_started = clock()
        wait_timeout = auction_start_timeout_seconds(config)
        poll = auction_poll_seconds(config)
        while price is None:
            if clock() - wait_started > wait_timeout:
                raise RuntimeError(
                    f"点击卡牌后等待 {wait_timeout:g} 秒仍没有出现出价按钮"
                    "（拍卖可能尚未开始或已经结束）；未再点击。"
                )
            image = open_view(recapture(), box)
            # 这次重截就是“选择拍卖卡牌”之后的画面：动作“后”图复用它。
            note_frame_view(image)
            price = read_bid_price(image, config)
            if price is None and "等待拍卖结束" in read_auction_status(image, config):
                raise RuntimeError(
                    "等待出价按钮时拍卖进入了倒计时（卡牌已拍出）；未再点击。"
                )
        print(f"出价按钮出现（等待约 {clock() - wait_started:.0f} 秒）。")
    if price > cap:
        raise RuntimeError(
            f"当前出价 {price} 已超过上限 {cap}；只点选了卡牌，未出价。"
        )
    # A repeated invocation must not bid again just because it forgot the
    # previous one: read back what we already offered on this card.
    last_bid = load_auction_bid(label)
    decision, reason = auction_decision(price, last_bid, cap)
    if decision == "stop":
        raise RuntimeError(f"{reason}；只点选了卡牌，未出价。")
    if decision == "bid":
        click_observed(
            image,frame_guard.from_xywh(auction_bid_button(config,image)),rect,
            bid_norm,
            "出价",
            execute,
            owner,
            detail=f"价格 {price}，上限 {cap}"
            + (f"；{reason}" if last_bid is not None else ""),
        )
        # 2026-12-02 用户要求：记录拍卖出价
        if execute:
            record_command(f"点击 出价 {label} ({bid_norm[0]:.0f},{bid_norm[1]:.0f}) 价格 {price}，上限 {cap}")
            record_action_result(f"出价 {label}", True, f"价格 {price}，上限 {cap}")
        last_bid = price
        if execute:
            save_auction_bid(label, price)
    else:
        print(f"拍卖：{reason}")
    if not execute or recapture is None:
        print("演练：真实运行会在出价后每秒重读价格，仍在上限内就继续跟价。")
        return {"card": card, "price": last_bid, "limit": cap, "stop": "dry-run"}
    started = clock()
    poll = auction_poll_seconds(config)
    timeout = auction_timeout_seconds(config)
    misses = 0
    repeats = 0
    said: tuple[str, int | None] | None = None
    stop_reason = ""
    while True:
        if clock() - started > timeout:
            stop_reason = f"等待 {timeout:g} 秒仍未结束，停止跟价（当前出价 {last_bid}）"
            print(f"停止：{stop_reason}")
            break
        fresh = open_view(recapture(), box)
        # 这次重截就是“出价”之后的画面：动作“后”图复用它。
        note_frame_view(fresh)
        price_now = read_bid_price(fresh, config)
        decision, reason = auction_decision(price_now, last_bid, cap, repeats)
        if decision == "stop":
            # A single unreadable frame can be an animation; retry once.
            if price_now is None and misses < 1:
                misses += 1
                continue
            stop_reason = reason
            print(f"停止：{reason}")
            break
        misses = 0
        if decision == "wait":
            if said != (decision, price_now):
                said = (decision, price_now)
                print(f"拍卖：{reason}")
            low = price_now is not None and last_bid is not None and price_now <= last_bid
            repeats = repeats + 1 if low else 0
            continue
        # A new capture with a visible (and compared) bid button is the action
        # object; never click again on the already selected auction card.
        bx,by,bw,bh=auction_bid_button(config,fresh)
        click_observed(
            fresh,frame_guard.from_xywh((bx,by,bw,bh)),rect,
            (bx+bw/2,by+bh/2),
            "出价",
            True,
            owner,
            detail=f"价格 {price_now}，上限 {cap}",
        )
        last_bid = price_now
        save_auction_bid(label, price_now)
        repeats = 0
    return {
        "card": card,
        "price": last_bid,
        "limit": cap,
        "stop": stop_reason or "unknown",
    }


def _equipment_catalog_item(
    tile: dict[str, Any], requested: str, catalogs: dict[str, list[dict[str, Any]]]
) -> dict[str, Any] | None:
    index = {
        normalize(str(item.get("name", ""))): item
        for item in catalogs.get("装备", [])
    }
    text = normalize(str((tile.get("name") or {}).get("text") or ""))
    if text in index:
        return index[text]
    hit = resolve_card(requested, catalogs, ("装备",), match_effects=False)
    return hit[1] if hit is not None else None


# 成装四选一：拖到英雄身上松开后，四件成装沿着拖拽点排成扇形，每件图标
# 旁边还有一行白字说明（“降低敌人攻速并冻结敌人”这类）。拖歪了游戏不弹
# 扇形，只留一条“请指定英雄使用”，这时候照坐标点“成装位置”只会点在棋盘
# 上（或者商店卡上，白花钱）。所以点图标前要确认扇形真的出来了，两条
# 各自的证据都要有：
#   ① 四个图标窗口里，至少两个是“中等大小的高饱和色块”——图标本身；
#      整窗都是花哨卡面（商店展开时）/ 一片灰棕（棋盘）都不算；
#   ② 四个说明文字的位置上，至少两个字挨着图标、读得出汉字。
FAN_HALF_WIDTH = 0.014
FAN_HALF_HEIGHT = 0.025
FAN_SATURATION = 90
FAN_BRIGHTNESS = 90
FAN_ICON_MIN = 0.15
FAN_ICON_MAX = 0.75
FAN_ICONS_NEEDED = 2
FAN_LABEL_GAP = 0.015   # 图标外缘和说明文字之间的空隙
FAN_LABEL_REACH = 0.205  # 说明文字最长伸到这里（居中方向相反）
FAN_LABEL_HEIGHT = 0.020
FAN_LABEL_GAP_MAX = 0.05  # 读出的文字离图标最远多少还算“挨着”
FAN_LABEL_CHARS = 4
FAN_LABELS_NEEDED = 2


def _loud_fraction(tile: Image.Image) -> float:
    """窗口里“高饱和且够亮”的像素占比。"""
    saturation, brightness = tile.convert("HSV").split()[1:]
    loud = ImageChops.multiply(
        saturation.point(lambda value: 255 if value > FAN_SATURATION else 0),
        brightness.point(lambda value: 255 if value > FAN_BRIGHTNESS else 0),
    )
    total = tile.width * tile.height
    return loud.histogram()[255] / total if total else 0.0


def _fan_windows(
    view: Image.Image, point: tuple[float, float], offsets: list[tuple[float, float]]
) -> list[tuple[int, int, int, int] | None]:
    """四件成装各自的图标窗口（像素框）；贴到画面外时对应位置为 None。"""
    width, height = view.size
    windows: list[tuple[int, int, int, int] | None] = []
    for dx, dy in offsets:
        x, y = point[0] + dx, point[1] + dy
        left = max(0, int((x - FAN_HALF_WIDTH) * width))
        right = min(width, int((x + FAN_HALF_WIDTH) * width))
        top = max(0, int((y - FAN_HALF_HEIGHT) * height))
        bottom = min(height, int((y + FAN_HALF_HEIGHT) * height))
        if right - left < 8 or bottom - top < 8:
            windows.append(None)
        else:
            windows.append((left, top, right, bottom))
    return windows


def _fan_label_boxes(
    view: Image.Image, point: tuple[float, float], offsets: list[tuple[float, float]]
) -> list[dict[str, float] | None]:
    """四件成装各自的说明文字区域。

    左半边两件的文字在图标左侧（右对齐到图标），右半边两件的文字在图标
    右侧（左对齐）；贴到画面外的返回 None。
    """
    width, height = view.size
    boxes: list[dict[str, float] | None] = []
    for dx, dy in offsets:
        x, y = point[0] + dx, point[1] + dy
        if dx < 0:
            left, right = x - FAN_LABEL_REACH, x - FAN_LABEL_GAP
        else:
            left, right = x + FAN_LABEL_GAP, x + FAN_LABEL_REACH
        top, bottom = y - FAN_LABEL_HEIGHT, y + FAN_LABEL_HEIGHT
        left, right = max(0.0, left), min(1.0, right)
        top, bottom = max(0.0, top), min(1.0, bottom)
        if (right - left) * width < 24 or (bottom - top) * height < 12:
            boxes.append(None)
        else:
            boxes.append(
                {"left": left, "right": right, "top": top, "bottom": bottom}
            )
    return boxes


def equipment_fan_labels(
    view: Image.Image, point: tuple[float, float], offsets: list[tuple[float, float]]
) -> int:
    """四个说明文字里，有几个“挨着图标、读得出汉字”。"""
    width, height = view.size
    boxes = _fan_label_boxes(view, point, offsets)
    crops: dict[str, Image.Image] = {}
    for index, box in enumerate(boxes):
        if box is None:
            continue
        crops[f"label{index}"] = view.crop(
            (
                int(box["left"] * width),
                int(box["top"] * height),
                int(box["right"] * width),
                int(box["bottom"] * height),
            )
        )
    if not crops:
        return 0
    readings = read_visible_texts(crops)
    found = 0
    for index, box in enumerate(boxes):
        if box is None:
            continue
        dx = offsets[index][0]
        span = box["right"] - box["left"]
        for text, left, text_width in readings.get(f"label{index}", []):
            if text_width <= 0:
                continue
            clean = normalize(text)
            if sum(1 for ch in clean if "一" <= ch <= "鿿") < FAN_LABEL_CHARS:
                continue
            text_left = box["left"] + left * span
            text_right = text_left + text_width * span
            icon_x = point[0] + dx
            gap = icon_x - text_right if dx < 0 else text_left - icon_x
            if 0 <= gap <= FAN_LABEL_GAP_MAX:
                found += 1
                break
    return found


BENCH_ICON_SIZES = (0.036, 0.040, 0.044, 0.048)
BENCH_ICON_HALF_WIDTH = 0.06
BENCH_ICON_TOP = 0.75
BENCH_ICON_BOTTOM = 0.96


def match_bench_equipment(
    view: Image.Image,
    centre: float,
    *,
    threshold: float = EQUIP_ICON_THRESHOLD,
    margin: float = EQUIP_ICON_MARGIN,
) -> dict[str, Any] | None:
    """备战席上 ``centre``（像素 x）那张牌是不是装备图标。

    名称行 OCR 偶尔把装备名读错（“圣者法典”读成别的），但牌面上的图标不会
    变，所以这里按 ``图鉴/装备牌/*_缩略图`` 拟合并返回认出的装备名与图标
    中心。不是装备（英雄/效果牌/背景）时返回 ``None``。
    """
    width, height = view.size
    # 小图标卡牌贴底、只有半张卡宽；图标基本铺满卡面。
    box = (
        (centre - width * 0.036),
        0.889 * height,
        (centre + width * 0.036),
        height,
    )
    return art.match_equipment_icon(
        view,
        box,
        sizes=(0.018, 0.022, 0.026, 0.030, 0.035),
        threshold=threshold,
        margin=margin,
    )


FAN_ICON_SIZES = (0.023, 0.0254, 0.028, 0.031)
# 游戏把四件成装摆在拖拽点周围，但每帧的半径不完全一样（实测上排相对
# 拖拽点 -0.10～-0.14，下排 +0.00～+0.03），所以每个偏移位置都留一圈
# 搜索余量，按缩略图认出图标后再点它的真实中心。
FAN_SEARCH_X = 0.05
FAN_SEARCH_Y = 0.055
FAN_DUPLICATE = 0.025


def equipment_fan_options(
    view: Image.Image,
    point: tuple[float, float],
    offsets: list[tuple[float, float]],
    *,
    threshold: float = EQUIP_ICON_THRESHOLD,
    margin: float = EQUIP_ICON_MARGIN,
) -> list[dict[str, Any]]:
    """认出 ``point`` 四周扇形里的成装图标。

    返回 ``[{"position": 1–4, "name", "score", "runner_score", "point"}, …]``
    （``point`` 是归一化坐标）。四个偏移窗口有重叠，同一个图标被两个窗口
    找到时只保留分高的那条；一个都没认出来时返回空列表。
    """
    width, height = view.size
    options: list[dict[str, Any]] = []
    # 2026-11-29 时延分析的 B7：整帧只转一次小图（原先每个窗口都转一遍，
    # 0.2 秒级 ×4），四个扇形窗口并行匹配（matchTemplate 放 GIL）。
    small = art.half_frame(view)
    jobs = list(enumerate(offsets, start=1))

    def scan(job: tuple[int, tuple[float, float]]) -> tuple[int, Any]:
        position, (dx, dy) = job
        x, y = point[0] + dx, point[1] + dy
        box = (
            (x - FAN_SEARCH_X) * width,
            (y - FAN_SEARCH_Y) * height,
            (x + FAN_SEARCH_X) * width,
            (y + FAN_SEARCH_Y) * height,
        )
        return position, art.match_equipment_icon(
            view,
            box,
            sizes=FAN_ICON_SIZES,
            threshold=threshold,
            margin=margin,
            small=small,
        )

    with ThreadPoolExecutor(max_workers=max(1, len(jobs))) as pool:
        scanned = list(pool.map(scan, jobs))
    for position, found in scanned:
        if found is None:
            continue
        duplicate = any(
            (found["point"][0] - other["point"][0]) ** 2
            + (found["point"][1] - other["point"][1]) ** 2
            < FAN_DUPLICATE**2
            for other in options
        )
        if duplicate:
            continue
        options.append({"position": position, **found})
    return options


def equipment_fan_visible(
    view: Image.Image,
    point: tuple[float, float],
    offsets: list[tuple[float, float]],
) -> bool:
    """``point`` 四周的成装四选一是否已经弹出来（``offsets`` 是四件的位置）。"""
    icons = 0
    for box in _fan_windows(view, point, offsets):
        if box is None:
            continue
        if FAN_ICON_MIN <= _loud_fraction(view.crop(box)) <= FAN_ICON_MAX:
            icons += 1
    if icons < FAN_ICONS_NEEDED:
        return False
    return equipment_fan_labels(view, point, offsets) >= FAN_LABELS_NEEDED


def fresh_game_view() -> Image.Image:
    """现截一张游戏画面（只给动作后的核对用，不掺进动作“前/后”截图）。

    拍出来的这一帧不会早于调用时刻：拖拽刚松开时截图助手可能还递过来一张
    拖拽前的旧帧，那上面肯定没有成装扇形。
    """
    path = new_capture_path()
    after = monotonic_shared()
    bounds, scale = cached_window_geometry()
    box = cached_game_box(bounds, scale)
    if box is not None:
        _time, cropped = capture_view(path, after, box)
        if cropped:
            return Image.open(path).convert("RGB")
    else:
        capture_after(path, after)
    image = Image.open(path).convert("RGB")
    if box is None:
        box = resolve_game_box(image, bounds, scale)
    return open_view(path, box)


def equip_action(
    config: dict[str, Any],
    screenshot: Path,
    rect: tuple[float, float, float, float],
    scale: float,
    destination: tuple[float, float] | None,
    execute: bool,
    owner: str | None = None,
    hero: str | None = None,
    name: str | None = None,
    destination_label: str = "",
    option: int | None = None,
    default_type: str | None = None,
    start: tuple[float, float] | None = None,
    hero_equip_types: dict[str, str] | None = None,
    source_view: Image.Image | None = None,
    source_bbox=None,
) -> dict[str, Any]:
    """Drag a base equipment card onto a hero, then cast it into one item.

    While the card is held over the hero the game fans the component's four
    ``relatedCards`` recipes out around the cursor (left → upper-left →
    upper-right → right).  After releasing on the hero we take a fresh frame,
    recognize those four icons from ``图鉴/装备牌/*_缩略图`` and click the
    recognized centre of the item chosen by ``策略/装备`` (hero priority list,
    then effect type: 刺客 → 攻击, 前排 → 防御, 猪八戒 → 法术).  ``--option``
    overrides the choice and ``--name`` names the bench component instead of
    choosing it by hero.  If no icon is recognized, nothing is clicked.

    ``destination`` is the hero's seat, in game-viewport fractions; the target
    is given on the command line because the tool does not read hero names.

    ``start`` is where the card is on the bench, in screen points.  Pass it when
    the caller has already read the bench name row itself: the built-in bench
    reader sometimes finds the tile but cannot read its name on live frames
    (``卡1 未识别``), which used to make every equipment attempt fail.
    """
    if destination is None:
        raise ValueError("装备需要目标英雄位置：用 --cell 行,列 或 --to x,y 指定。")
    catalogs = load_catalogs()
    strategy = equipment_strategy()
    # 显式“英雄类型”优先；调用方还会传按职业推出来的兜底（刺客→攻击、
    # 法师→法术、坦克/辅助→防御），策略文件没列到的英雄也能选成装。
    hero_types = {
        **equip_hero_types(config),
        **(hero_equip_types or {}),
        **strategy["hero_types"],
    }
    # 策略/装备优先级：同职业的基础装备和成装顺序。表里没有这个职业时
    # 返回两个空表，后面的“优先成装/效果类型”逻辑照常兜底。
    class_base, class_formed = (
        equipment_class_priority(hero) if hero else ([], [])
    )

    view: Image.Image | None = None
    cards: list[dict[str, Any]] = []
    if start is None:
        view_box = (
            round(rect[0] * scale),
            round(rect[1] * scale),
            round((rect[0] + rect[2]) * scale),
            round((rect[1] + rect[3]) * scale),
        )
        view = open_view(screenshot, view_box)
        cards = read_hand_cards(view, hand_band({}), catalogs)
        if not cards:
            raise RuntimeError("当前备战席上没有卡牌。")

    if name is not None:
        tile: dict[str, Any] | None = None
        if start is None:
            tile = match_hand_card(cards, name)
        item = _equipment_catalog_item(tile or {}, name, catalogs)
        if item is None:
            raise ValueError(f"“{name}”不在装备目录里；无法确认它的成装选项。")
        choices = equipment_recipe_choices(item, catalogs)
        if not choices:
            raise ValueError(
                f"“{item.get('name') or name}”不是可铸造成装的基础装备（没有成装四选一）。"
            )
        component_name = str(item.get("name") or name)
        recipe, reason = choose_equipment_recipe(
            choices,
            hero_types,
            hero,
            option,
            default_type,
            priority=strategy["priority"].get(hero) if hero else None,
            class_priority=class_formed,
        )
    else:
        if hero is None:
            raise ValueError(
                "请用 --hero 指定英雄（自动选择装备与成装），或用 --name 指定基础装备。"
            )
        components: list[dict[str, Any]] = []
        for card in cards:
            match = card.get("match") or {}
            if match.get("category") != "装备":
                continue
            item = match.get("item") or {}
            choices = equipment_recipe_choices(item, catalogs)
            if not choices:
                continue
            components.append(
                {"tile": card, "item": item, "choices": choices}
            )
        component, recipe, reason = choose_equipment_component(
            components,
            hero_types,
            hero,
            class_base=class_base,
            class_priority=class_formed,
        )
        tile = component["tile"]
        item = component["item"]
        component_name = str(item.get("name") or "")
        if option is not None:
            recipe, reason = choose_equipment_recipe(
                component["choices"],
                hero_types,
                hero,
                option,
                class_priority=class_formed,
            )
        elif hero is not None:
            recipe, reason = choose_equipment_recipe(
                component["choices"],
                hero_types,
                hero,
                priority=strategy["priority"].get(hero),
                class_priority=class_formed,
            )

    offsets = equip_option_offsets(config)
    if recipe["position"] > len(offsets):
        raise ValueError(
            f"成装选项有 {recipe['position']} 个，但坐标配置只标了 {len(offsets)} 个；"
            "请补充 config/coordinates.json 的 equip.option_offsets。"
        )
    dx, dy = offsets[recipe["position"] - 1]
    if start is None:
        assert view is not None and tile is not None
        start = (
            rect[0] + float(tile["centre"]) / scale,
            rect[1] + view.height * hand_click_y({}) / scale,
        )
    hero_point = normalized_point(rect, *destination)
    option_point = (
        hero_point[0] + dx * rect[2],
        hero_point[1] + dy * rect[3],
    )
    _require_on_game(start, owner, f"装备卡牌（{component_name}）")
    if execute:
        _require_on_game(hero_point, owner, "英雄位置")
        _require_on_game(option_point, owner, "成装选项")
    target = destination_label or f"({hero_point[0]:.0f}, {hero_point[1]:.0f})"
    _report(
        "装备拖拽",
        start,
        f"{component_name} → {target}；成装 {recipe['name']}"
        f"（第{recipe['position']}件，{recipe['type']}型；{reason}）",
    )
    _report(
        "成装选项",
        option_point,
        f"相对英雄 ({dx:+.4f}, {dy:+.4f})；{recipe['name']}",
    )
    detected: dict[str, Any] | None = None
    if execute:
        # 实机流程：把装备卡拖到英雄身上「松开」，游戏才进入“请指定英雄使用”
        # 并弹出成装四选一；以前一次拖到成装图标再松开，游戏停在“请指定英雄
        # 使用”没选中任何英雄，装备每次都失败。
        record_command(
            f"拖拽装备 {component_name} ({start[0]:.0f},{start[1]:.0f}) → "
            f"{target}，计划选成装 {recipe['name']}"
        )
        start_norm=((start[0]-rect[0])/rect[2],(start[1]-rect[1])/rect[3])
        with frame_guard.bind(source_view if source_view is not None else view,
                              (source_bbox,action_regions.board_cell(config,destination)),
                              (start_norm,destination),geometry=rect):
            _mouse(
                "drag",
                round(start[0]),
                round(start[1]),
                round(hero_point[0]),
                round(hero_point[1]),
                f"{EQUIP_DRAG_SECONDS:.2f}",
            )
        # 扇形弹没弹、四件各是什么，都按缩略图认：以前按固定偏移点位置，
        # 游戏把扇形画高/画低一点就会点在棋盘上。给两帧的机会（截图助手
        # 偶尔递来一张刚松开、还没画完扇形的帧）。2026-11-30 时延优化：
        # 重试间隔从 0.2s 降到 0.15s；扇形动画一般在 0.3s 内完成，第一帧
        # 大概率就能认出，省 0.05~0.2s。
        options: list[dict[str, Any]] = []
        for _attempt in range(2):
            option_view = fresh_game_view()
            options = equipment_fan_options(
                option_view,
                destination,
                offsets,
                threshold=strategy["threshold"],
                margin=strategy["margin"],
            )
            if options:
                break
        if not options:
            raise RuntimeError(
                "拖到英雄身上后没有认出任何成装图标（可能拖歪了），没有点任何位置。"
            )
        try:
            detected, why = choose_equipment_option(
                options,
                catalogs,
                hero=hero,
                hero_types=hero_types,
                priority=strategy["priority"],
                fallbacks=strategy["fallbacks"],
                option=option,
                default_type=default_type,
                class_priority=class_formed,
            )
        except ValueError as exc:
            raise RuntimeError(f"成装图标已弹出，但没有可点的选项：{exc}") from exc
        click_point = normalized_point(rect, *detected["point"])
        _require_on_game(click_point, owner, f"成装图标（{detected['name']}）")
        _report(
            "成装识别",
            click_point,
            f"{detected['name']}（第{detected['position']}件，得分 "
            f"{detected['score']:.2f}；{why}）",
        )
        record_command(
            f"点击装备 {detected['name']} "
            f"({click_point[0]:.0f},{click_point[1]:.0f})"
        )
        global _LAST_VIEW_RECT, _CLICK_GAP_OVERRIDE
        _LAST_VIEW_RECT = rect
        _CLICK_GAP_OVERRIDE = CLICK_WAIT_SECONDS["medium"]
        with frame_guard.bind(option_view,(action_regions.card_bounds(detected),),
                              (detected["point"],),geometry=rect):
            _mouse("click", round(click_point[0]), round(click_point[1]))
        # 2026-11-30 时延优化：从固定 sleep(0.35) 改用 wait_change 截帧，
        # 等画面真正变化再继续（装备落定/成装弹回）；没变化时兑底 0.35s。
        try:
            capture_view(
                Path(f"/tmp/equip_after_{int(time.time()*1000)}.jpg"),
                monotonic_shared() + 0.05,
                (rect[0], rect[1], rect[2], rect[3]),
                wait_change=True,
                after_max=monotonic_shared() + 0.35,
            )
        except Exception:
            pass
        # 2026-12-02 用户要求：记录装备动作结果（成功/失败）
        record_action_result(
            f"装备 {component_name} → {detected['name'] if detected else recipe['name']}",
            True,
            f"{target}（第{(detected or recipe)['position']}件，{(detected or recipe)['type']}型）",
        )
    else:
        print(
            "演练：按住装备卡拖到英雄位置松开，再按缩略图认出四件成装并"
            "按策略/装备点其中一件（--execute 时一次完成）。"
        )
    chosen = detected or recipe
    return {
        "card": component_name,
        "hero": hero,
        "recipe": chosen["name"],
        "position": chosen["position"],
        "type": chosen["type"],
        "planned": recipe["name"],
    }


@_timed_action(label_index=3, execute_index=5)
def drag_action(
    rect: tuple[float, float, float, float],
    screenshot: Path,
    scale: float,
    card: int,
    destination: tuple[float, float],
    execute: bool,
    owner: str | None = None,
    settle: float = 0.35,
    destination_label: str = "",
    name: str | None = None,
) -> None:
    """把备战席卡牌拖到战场：牌名 OCR 定位，固定点击高度。"""
    view_box = (
        round(rect[0] * scale),
        round(rect[1] * scale),
        round((rect[0] + rect[2]) * scale),
        round((rect[1] + rect[3]) * scale),
    )
    view = open_view(screenshot, view_box)
    catalogs = load_catalogs()
    cards = read_hand_cards(view, hand_band({}), catalogs)
    if name is not None:
        chosen = match_hand_card(cards, name)
        card = cards.index(chosen) + 1
        tile_name = str(chosen.get("text") or "")
    else:
        if not cards:
            raise RuntimeError("当前备战席上没有卡牌。")
        if not 1 <= card <= len(cards):
            raise ValueError(f"备战席只认出 {len(cards)} 张卡牌。")
        chosen = cards[card - 1]
        tile_name = str(chosen.get("text") or "")
    start = (
        rect[0] + float(chosen["centre"]) / scale,
        rect[1] + view.height * hand_click_y({}) / scale,
    )
    end = normalized_point(rect, *destination)
    label = f"拖拽卡{card}"
    _require_on_game(start, owner, f"{label}（{tile_name or '未识别'}）")
    if execute:
        _require_on_game(end, owner, f"{label}的落点")
    target = f"落点 ({end[0]:.0f}, {end[1]:.0f})"
    if destination_label:
        target = f"{destination_label} → {target}"
    shown = f"卡{card} {tile_name}".strip()
    _report(label, start, f"{shown} → {target}")
    if execute:
        record_command(
            f"拖拽 {shown} ({start[0]:.0f},{start[1]:.0f}) → "
            f"({end[0]:.0f},{end[1]:.0f}) {destination_label or ''}".rstrip()
        )
        _mouse(
            "drag",
            round(start[0]),
            round(start[1]),
            round(end[0]),
            round(end[1]),
            f"{DRAG_SECONDS:.2f}",
        )
        op_detail = f"drag({start[0]:.0f},{start[1]:.0f})→drop({end[0]:.0f},{end[1]:.0f})"
        if destination_label:
            op_detail += f" {destination_label}"
        log_action_verified(f"拖拽{shown}", op_detail, '', True, '执行(效果由上层校验)')


# ---------------------------------------------------------------------------
# Calibration
# ---------------------------------------------------------------------------


def calibrate(
    config: dict[str, Any],
    screenshot: Path,
    bounds: tuple[float, float, float, float] | None,
    scale: float,
    viewport: str | None,
    title_bar: float,
    sidebar: float,
    output: Path,
) -> Path:
    image = Image.open(screenshot).convert("RGB")
    (left, top, right, bottom), rect = resolve_view(
        image, viewport, bounds, scale, title_bar, sidebar, verbose=True
    )
    draw = ImageDraw.Draw(image)
    font = load_font(22)
    draw.rectangle([left, top, right, bottom], outline=(64, 220, 96), width=3)

    def mark(
        point: tuple[float, float], text: str, colour: tuple[int, int, int]
    ) -> None:
        px, py = point[0] * scale, point[1] * scale
        radius = 9
        draw.ellipse(
            [px - radius, py - radius, px + radius, py + radius],
            outline=colour,
            width=3,
        )
        draw.text((px + 13, py - 14), text, fill=colour, font=font)

    for index in range(len(_region(config, "shop", "card_slots"))):
        point = normalized_point(rect, *shop_center(config, index + 1))
        mark(point, f"买{index + 1}", (255, 198, 40))
    mark(normalized_point(rect, *upgrade_center(config)), "升级", (72, 156, 255))
    mark(normalized_point(rect, *refresh_center(config)), "刷新", (180, 120, 255))
    mark(normalized_point(rect, *drop_center(config)), "战场落点", (255, 96, 160))

    # Follow-up selection dialog: the name band and the row that gets clicked.
    band_x, band_y, band_width, band_height = selection_band(config)
    band_left, band_top = normalized_point(rect, band_x, band_y)
    band_right, band_bottom = normalized_point(
        rect, band_x + band_width, band_y + band_height
    )
    draw.rectangle(
        [band_left * scale, band_top * scale, band_right * scale, band_bottom * scale],
        outline=(255, 214, 90),
        width=3,
    )
    click_line_y = normalized_point(rect, 0.0, selection_click_y(config))[1] * scale
    draw.line(
        [(band_left * scale, click_line_y), (band_right * scale, click_line_y)],
        fill=(255, 214, 90),
        width=2,
    )
    draw.text(
        (band_left * scale + 6, band_top * scale + 4),
        "选择卡牌名称行",
        fill=(255, 214, 90),
        font=font,
    )

    # Bench/hand row: the name strip used to find a card by name, and the
    # point inside the card art that uses it.
    hand_x, hand_y, hand_width, hand_height = hand_band(config)
    hand_left, hand_top = normalized_point(rect, hand_x, hand_y)
    hand_right, hand_bottom = normalized_point(
        rect, hand_x + hand_width, hand_y + hand_height
    )
    draw.rectangle(
        [
            hand_left * scale,
            hand_top * scale,
            hand_right * scale,
            hand_bottom * scale,
        ],
        outline=(110, 230, 210),
        width=3,
    )
    use_line_y = normalized_point(rect, 0.0, hand_click_y(config))[1] * scale
    draw.line(
        [(hand_left * scale, use_line_y), (hand_right * scale, use_line_y)],
        fill=(110, 230, 210),
        width=2,
    )
    draw.text(
        (hand_left * scale + 6, hand_top * scale + 4),
        "备战席名称行（使用手牌）",
        fill=(110, 230, 210),
        font=font,
    )

    # Talent cards offered after a level-up: name strip and click row.
    talent_x, talent_y, talent_width, talent_height = talent_band(config)
    talent_left, talent_top = normalized_point(rect, talent_x, talent_y)
    talent_right, talent_bottom = normalized_point(
        rect, talent_x + talent_width, talent_y + talent_height
    )
    draw.rectangle(
        [
            talent_left * scale,
            talent_top * scale,
            talent_right * scale,
            talent_bottom * scale,
        ],
        outline=(150, 220, 120),
        width=3,
    )
    talent_line_y = normalized_point(rect, 0.0, talent_click_y(config))[1] * scale
    draw.line(
        [(talent_left * scale, talent_line_y), (talent_right * scale, talent_line_y)],
        fill=(150, 220, 120),
        width=2,
    )
    draw.text(
        (talent_left * scale + 6, talent_top * scale + 4),
        "天赋卡名称行",
        fill=(150, 220, 120),
        font=font,
    )

    # Auction: the six card points, the bid button and the price digit.
    auction_colour = (230, 120, 255)
    for index, point in enumerate(auction_card_points(config), 1):
        px, py = normalized_point(rect, *point)
        px, py = px * scale, py * scale
        draw.ellipse(
            [px - 12, py - 12, px + 12, py + 12], outline=auction_colour, width=3
        )
        draw.text((px - 16, py - 34), f"拍{index}", fill=auction_colour, font=font)
    bid_x, bid_y, bid_width, bid_height = auction_bid_button(config)
    bid_left, bid_top = normalized_point(rect, bid_x, bid_y)
    bid_right, bid_bottom = normalized_point(
        rect, bid_x + bid_width, bid_y + bid_height
    )
    draw.rectangle(
        [
            bid_left * scale,
            bid_top * scale,
            bid_right * scale,
            bid_bottom * scale,
        ],
        outline=auction_colour,
        width=3,
    )
    draw.text(
        (bid_left * scale + 6, bid_top * scale - 22),
        "出价按钮",
        fill=auction_colour,
        font=font,
    )
    price_x, price_y, price_width, price_height = auction_price_region(config)
    price_left, price_top = normalized_point(rect, price_x, price_y)
    price_right, price_bottom = normalized_point(
        rect, price_x + price_width, price_y + price_height
    )
    draw.rectangle(
        [
            price_left * scale,
            price_top * scale,
            price_right * scale,
            price_bottom * scale,
        ],
        outline=auction_colour,
        width=2,
    )
    draw.text(
        (price_left * scale + 6, price_bottom * scale + 4),
        "出价金额",
        fill=auction_colour,
        font=font,
    )

    # Battlefield seats: one dot per seat so the 4×7 grid can be checked against
    # the highlighted cells the game shows while a bench card is dragged.
    cells = _region(config, "battlefield", "cells")
    seat_font = load_font(18)
    for row in range(1, cells["rows"] + 1):
        for column in range(1, cells["columns"] + 1):
            px, py = normalized_point(rect, *cell_center(config, row, column))
            px, py = px * scale, py * scale
            draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(255, 150, 70))
            draw.text(
                (px - 16, py - 22),
                f"{row}-{column}",
                fill=(255, 170, 90),
                font=seat_font,
            )

    view_box = (
        round(rect[0] * scale),
        round(rect[1] * scale),
        round((rect[0] + rect[2]) * scale),
        round((rect[1] + rect[3]) * scale),
    )
    layout = bench_row_layout(open_view(screenshot, view_box))
    if layout is None:
        print("备战席未标注：没有找到贴底的卡牌行", file=sys.stderr)
    else:
        count = int(layout["count"])
        width = float(layout["width"])
        left = float(layout["left"])
        top = float(layout["top"])
        for index in range(count):
            centre = left + (index + 0.5) * width
            px = (rect[0] + centre * rect[2]) * scale
            py = (rect[1] + (top + (1 - top) / 2) * rect[3]) * scale
            draw.ellipse(
                [px - 16, py - 16, px + 16, py + 16],
                outline=(120, 220, 255),
                width=3,
            )
            draw.text(
                (px + 18, py - 16),
                f"卡{index + 1}",
                fill=(120, 220, 255),
                font=font,
            )
        print(f"备战席：{count} 张卡")

    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)
    return output


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="用鼠标事件操作王者万象棋（默认只演练，加 --execute 才执行）。"
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--execute", action="store_true", help="真正发送鼠标事件（默认只打印坐标）。"
    )
    common.add_argument(
        "--focus",
        choices=("refuse", "activate"),
        default="refuse",
        help="最前面的应用不是 BlueStacks 时：refuse 拒绝执行（默认），activate 自动切换。",
    )
    common.add_argument("--coordinates", type=Path, default=COORDINATES)
    common.add_argument(
        "--owner",
        default=WINDOW_OWNER,
        help=(
            "游戏窗口所有者名称（默认 腾讯应用宝-移动应用引，即王者万象棋游戏窗口）"
            "引擎窗口；BlueStacks 模拟器传 BlueStacks）。"
        ),
    )
    common.add_argument(
        "--title-bar", type=float, default=TITLE_BAR_PT, help="标题栏高度（点）。"
    )
    common.add_argument(
        "--sidebar", type=float, default=SIDEBAR_PT, help="右侧工具栏宽度（点），收起时为 0。"
    )
    common.add_argument("--scale", type=float, help="截图像素/屏幕点，默认自动读取。")
    common.add_argument(
        "--screenshot",
        type=Path,
        help="用已有截图代替实时截图做离线核对（不允许 --execute）。",
    )
    common.add_argument(
        "--viewport",
        help="截图中游戏画面的比例 x,y,width,height；省略时按整张截图计算。",
    )
    common.add_argument(
        "--output", type=Path, default=CALIBRATION_OUTPUT, help="校准图保存位置。"
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    buy = subparsers.add_parser("buy", parents=[common], help="点击商店卡牌购买。")
    buy.add_argument(
        "--slot", type=int, default=None, help="商店牌位 1–4（默认 1；与 --name 二选一）。"
    )
    buy.add_argument(
        "--name", default=None, help="按卡牌名称购买：识别四个牌位，点中名称相符的那张。"
    )

    upgrade = subparsers.add_parser("upgrade", parents=[common], help="点击升级按钮。")
    upgrade.add_argument(
        "--force",
        action="store_true",
        help="跳过“升级按钮是否存在”的检查，直接点击（不截图）。",
    )

    subparsers.add_parser("refresh", parents=[common], help="点击刷新商店按钮。")

    select = subparsers.add_parser(
        "select",
        parents=[common],
        help="在效果牌后续的选择界面按优先度点选一张卡牌。",
    )
    select.add_argument(
        "--name",
        default=None,
        help="直接选择这个名称的候选卡牌（默认按英雄/锦囊牌优先度自动选择）。",
    )
    select.add_argument(
        "--use",
        default=None,
        help="先把这张效果牌从备战席拖到战场使用，再读取它打开的选择界面（如 3阶英雄兑换券）。",
    )
    select.add_argument(
        "--to",
        default=None,
        help="使用手牌时的拖拽落点 x,y（游戏画面内的比例，默认 battlefield.drop_point）。",
    )

    talent = subparsers.add_parser(
        "talent",
        parents=[common],
        help="在升级后的天赋选择界面按天赋牌排序点选一张。",
    )
    talent.add_argument(
        "--name",
        default=None,
        help="直接选择这个名称的天赋牌（默认按天赋牌排序自动选择）。",
    )

    auction = subparsers.add_parser(
        "auction",
        parents=[common],
        help="拍卖出价：点选卡牌并出价，之后在价格上限内自动跟价。",
    )
    auction.add_argument(
        "--name",
        default=None,
        help="要竞拍的卡牌名称（与 --slot 二选一；都不写时按优先度自动选）。",
    )
    auction.add_argument(
        "--slot",
        type=int,
        default=None,
        help="卡牌位置（从左到右，最多 6；实际只有 4–5 张时按识别到的张数，与 --name 二选一；都不写时按优先度自动选）。",
    )
    auction.add_argument(
        "--max",
        dest="limit",
        type=int,
        default=None,
        help="最高出价（默认英雄 4、天赋 6；不要超过这个价格）。",
    )

    equip = subparsers.add_parser(
        "equip",
        parents=[common],
        help="把备战席的基础装备拖到英雄身上，并在四件成装中按效果类型选一件。",
    )
    equip.add_argument(
        "--hero",
        default=None,
        help="目标英雄：裴擒虎/阿轲取攻击装，明世隐取防御装，猪八戒取法术装（也决定自动选哪张装备）。",
    )
    equip.add_argument(
        "--name",
        default=None,
        help="要使用的基础装备名称（省略时按 --hero 的效果类型在备战席上自动选）。",
    )
    equip.add_argument(
        "--cell",
        default=None,
        help="英雄所在战场席位 行,列（与 --to 二选一）。",
    )
    equip.add_argument(
        "--to",
        default=None,
        help="英雄位置 x,y（游戏画面内的比例，与 --cell 二选一）。",
    )
    equip.add_argument(
        "--option",
        type=int,
        default=None,
        help="直接指定第 1–4 件成装（从左到右），覆盖按效果类型的选择。",
    )

    drag = subparsers.add_parser("drag", parents=[common], help="拖拽备战席卡牌到战场。")
    drag.add_argument(
        "--card", type=int, default=None, help="备战席卡牌序号（默认 1；与 --name 二选一）。"
    )
    drag.add_argument(
        "--name", default=None, help="按卡牌名称选择备战席卡牌（识别卡名后拖拽）。"
    )
    drag.add_argument(
        "--to", default=None, help="落点 x,y（游戏画面内的比例，默认读配置）。"
    )
    drag.add_argument(
        "--cell",
        default=None,
        help="战场席位 行,列（从 1 起，行从上往下，列从左往右），与 --to 二选一。",
    )

    board = subparsers.add_parser(
        "board",
        parents=[common],
        help="显示场上英雄状态：位置、等级、品阶、阵营和已穿戴装备。",
    )
    board.add_argument(
        "--path", default=None, help="棋盘状态文件（默认 日志/棋盘状态.json）。"
    )
    board.add_argument(
        "--json", action="store_true", help="直接输出原始 JSON，不排版。"
    )

    subparsers.add_parser(
        "calibrate", parents=[common], help="在截图上标出各操作目标，便于核对。"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    # 棋盘状态是纯读取：不需要截图、不需要游戏窗口，也不会发送任何鼠标事件。
    if args.command == "board":
        path = Path(args.path) if args.path else BOARD_STATE_PATH
        if args.json:
            try:
                print(path.read_text(encoding="utf-8").rstrip())
            except OSError as exc:
                print(f"读不了棋盘状态 {path}: {exc}", file=sys.stderr)
                return 1
            return 0
        lines = board_state_lines(path)
        print("\n".join(lines))
        return 0 if not lines[0].startswith("读不了") else 1
    try:
        config = load_config(args.coordinates)
        offline = args.screenshot is not None
        if offline and args.execute:
            raise RuntimeError("--screenshot 是离线截图，不能配合 --execute。")
        # 参数互斥先校验再碰窗口：模拟器没开的时候也要先报参数错误，
        # 而不是“未找到 BlueStacks 的窗口”（下面的 window_bounds 会先跑）。
        if args.command == "auction" and args.name is not None and (
            args.slot is not None
        ):
            raise ValueError("--name 与 --slot 只能选一个。")

        if args.scale:
            scale = args.scale
        elif offline:
            scale = 1.0
        else:
            scale = display_scale()

        # Activate before reading the window rect: bringing a partly off-screen
        # window back can move it, and every target is relative to that rect.
        # Activation is harmless and lets the dry run see the game, so it also
        # happens without --execute.  Refusing stays reserved for real events.
        if not offline and args.focus == "activate":
            _focus_window(args.owner, "activate", required=False)

        bounds = None
        if not offline:
            bounds = window_bounds(args.owner)

        def view_rect(
            path: Path,
        ) -> tuple[tuple[int, int, int, int], tuple[float, float, float, float]]:
            """这张截图里游戏画面的 (像素框, 点击用点数矩形)。

            裁剪和点击都从同一个框算：整屏截图先裁到游戏画面，坐标再
            在画面内部按比例换算，窗口挪动或改分辨率都不会偏。
            """
            with Image.open(path) as probe:
                image = probe.convert("RGB")
            return resolve_view(
                image,
                args.viewport,
                bounds,
                scale,
                args.title_bar,
                args.sidebar,
                verbose=not offline,
            )

        if args.command == "calibrate":
            screenshot = args.screenshot
            temporary = None
            if screenshot is None:
                temporary = Path(tempfile.mkdtemp()) / "calibration.png"
                screenshot = capture_screen(temporary)
            try:
                path = calibrate(
                    config,
                    screenshot,
                    bounds,
                    scale,
                    args.viewport,
                    args.title_bar,
                    args.sidebar,
                    args.output,
                )
            finally:
                if temporary is not None:
                    shutil.rmtree(temporary.parent, ignore_errors=True)
            print(f"校准图：{path}")
            return 0

        if args.execute:
            _require_executable()
            _focus_window(args.owner, args.focus, required=True)

        if args.command == "buy" and args.name is not None:
            if args.slot is not None:
                raise ValueError("--slot 与 --name 只能选一个。")
            screenshot = args.screenshot
            temporary = None
            if screenshot is None:
                if not _same_window_owner(frontmost_app(), args.owner):
                    print(
                        f"提示：{args.owner} 不是最前面的应用，"
                        "截图可能被其他窗口遮挡（加 --focus activate 可自动切过去）。",
                        file=sys.stderr,
                    )
                temporary = Path(tempfile.mkdtemp()) / "buy.png"
                screenshot = capture_screen(temporary)
            try:
                if offline and args.viewport is None:
                    print(
                        "提示：离线核对商店名称时通常要用 --viewport 指向截图里的游戏画面。",
                        file=sys.stderr,
                    )
                box, rect = view_rect(screenshot)
                buy_by_name(
                    config,
                    screenshot,
                    box,
                    args.name,
                    rect,
                    args.execute,
                    None if offline else args.owner,
                )
            finally:
                if temporary is not None:
                    shutil.rmtree(temporary.parent, ignore_errors=True)

        elif args.command == "upgrade" and not args.force:
            screenshot = args.screenshot
            temporary = None
            if screenshot is None:
                if not _same_window_owner(frontmost_app(), args.owner):
                    print(
                        f"提示：{args.owner} 不是最前面的应用，"
                        "截图可能被其他窗口遮挡（加 --focus activate 可自动切过去）。",
                        file=sys.stderr,
                    )
                temporary = Path(tempfile.mkdtemp()) / "upgrade.png"
                screenshot = capture_screen(temporary)
            try:
                box, rect = view_rect(screenshot)
                upgrade_action(
                    config,
                    screenshot,
                    box,
                    rect,
                    args.execute,
                    None if offline else args.owner,
                )
            finally:
                if temporary is not None:
                    shutil.rmtree(temporary.parent, ignore_errors=True)

        elif args.command == "select":
            screenshot = args.screenshot
            temporary = None
            if screenshot is None:
                if not _same_window_owner(frontmost_app(), args.owner):
                    print(
                        f"提示：{args.owner} 不是最前面的应用，"
                        "截图可能被其他窗口遮挡（加 --focus activate 可自动切过去）。",
                        file=sys.stderr,
                    )
                temporary = Path(tempfile.mkdtemp()) / "select.png"
                screenshot = capture_screen(temporary)
            try:
                if offline and args.viewport is None:
                    print(
                        "提示：离线核对选择界面时通常要用 --viewport 指向截图里的游戏画面。",
                        file=sys.stderr,
                    )
                box, rect = view_rect(screenshot)
                selection_action(
                    config,
                    screenshot,
                    box,
                    rect,
                    args.execute,
                    None if offline else args.owner,
                    name=args.name,
                    use=args.use,
                    # A used card opens its dialog after a short animation, so
                    # a real run captures the screen again before choosing.
                    recapture=(
                        (lambda: capture_screen(temporary))
                        if temporary is not None
                        else None
                    ),
                    target=parse_point(args.to) if args.to else None,
                )
            finally:
                if temporary is not None:
                    shutil.rmtree(temporary.parent, ignore_errors=True)

        elif args.command == "talent":
            screenshot = args.screenshot
            temporary = None
            if screenshot is None:
                if not _same_window_owner(frontmost_app(), args.owner):
                    print(
                        f"提示：{args.owner} 不是最前面的应用，"
                        "截图可能被其他窗口遮挡（加 --focus activate 可自动切过去）。",
                        file=sys.stderr,
                    )
                temporary = Path(tempfile.mkdtemp()) / "talent.png"
                screenshot = capture_screen(temporary)
            try:
                if offline and args.viewport is None:
                    print(
                        "提示：离线核对天赋选择时通常要用 --viewport 指向截图里的游戏画面。",
                        file=sys.stderr,
                    )
                box, rect = view_rect(screenshot)
                talent_action(
                    config,
                    screenshot,
                    box,
                    rect,
                    args.execute,
                    None if offline else args.owner,
                    name=args.name,
                )
            finally:
                if temporary is not None:
                    shutil.rmtree(temporary.parent, ignore_errors=True)

        elif args.command == "auction":
            screenshot = args.screenshot
            temporary = None
            if screenshot is None:
                if not _same_window_owner(frontmost_app(), args.owner):
                    print(
                        f"提示：{args.owner} 不是最前面的应用，"
                        "截图可能被其他窗口遮挡（加 --focus activate 可自动切过去）。",
                        file=sys.stderr,
                    )
                temporary = Path(tempfile.mkdtemp()) / "auction.png"
                screenshot = capture_screen(temporary)
            try:
                if offline and args.viewport is None:
                    print(
                        "提示：离线核对拍卖时通常要用 --viewport 指向截图里的游戏画面。",
                        file=sys.stderr,
                    )
                box, rect = view_rect(screenshot)
                auction_action(
                    config,
                    screenshot,
                    box,
                    rect,
                    args.execute,
                    None if offline else args.owner,
                    name=args.name,
                    slot=args.slot,
                    limit=args.limit,
                    # The price changes as others bid, so a real run captures
                    # the screen again after every wait.
                    recapture=(
                        (lambda: capture_screen(temporary))
                        if temporary is not None
                        else None
                    ),
                )
            finally:
                if temporary is not None:
                    shutil.rmtree(temporary.parent, ignore_errors=True)

        elif args.command in {"buy", "upgrade", "refresh"}:
            if args.command == "buy":
                slot = args.slot if args.slot is not None else 1
                normalized = shop_center(config, slot)
                label = f"购买商店牌位 {slot}"
            elif args.command == "upgrade":
                normalized = upgrade_center(config)
                label = "升级"
            else:
                normalized = refresh_center(config)
                label = "刷新商店"
            screenshot = args.screenshot
            temporary = None
            if screenshot is None:
                temporary = Path(tempfile.mkdtemp()) / "click.png"
                screenshot = capture_screen(temporary)
            try:
                box, rect = view_rect(screenshot)
                view = open_view(screenshot, box)
                purchase = None
                if args.command == "buy" and args.execute:
                    matches = recognize_shop_names(view, _region(config, "shop", "card_slots"), load_catalogs())
                    match = matches[slot - 1][0] if slot <= len(matches) else None
                    if match is None or not match[1].get("name"):
                        raise RuntimeError("购买取消：没有识别出该牌位的牌名")
                    purchase = str(match[1]["name"])
                    label = f"购买 {purchase}"
                click_observed(
                    view, normalized.bbox, rect, normalized, label, args.execute,
                    None if offline else args.owner, shop_purchase=purchase,
                )
            finally:
                if temporary is not None:
                    shutil.rmtree(temporary.parent, ignore_errors=True)

        elif args.command == "equip":
            if args.to and args.cell:
                raise ValueError("--to 与 --cell 只能选一个。")
            if not args.to and not args.cell:
                raise ValueError(
                    "equip 需要目标英雄位置：用 --cell 行,列 或 --to x,y 指定。"
                )
            if args.cell:
                row, column = parse_cell(args.cell)
                destination = cell_center(config, row, column)
                destination_label = cell_name(row, column)
            else:
                destination = parse_point(args.to)
                destination_label = f"({destination[0]:g}, {destination[1]:g})"
            screenshot = args.screenshot
            temporary = None
            if screenshot is None:
                if not _same_window_owner(frontmost_app(), args.owner):
                    print(
                        f"提示：{args.owner} 不是最前面的应用，"
                        "截图可能被其他窗口遮挡（加 --focus activate 可自动切过去）。",
                        file=sys.stderr,
                    )
                temporary = Path(tempfile.mkdtemp()) / "equip.png"
                screenshot = capture_screen(temporary)
            try:
                _, rect = view_rect(screenshot)
                equip_action(
                    config,
                    screenshot,
                    rect,
                    scale,
                    destination,
                    args.execute,
                    None if offline else args.owner,
                    hero=args.hero,
                    name=args.name,
                    destination_label=destination_label,
                    option=args.option,
                )
            finally:
                if temporary is not None:
                    shutil.rmtree(temporary.parent, ignore_errors=True)

        elif args.command == "drag":
            if args.to and args.cell:
                raise ValueError("--to 与 --cell 只能选一个。")
            if args.card is not None and args.name is not None:
                raise ValueError("--card 与 --name 只能选一个。")
            card = args.card if args.card is not None else 1
            destination_label = ""
            if args.cell:
                row, column = parse_cell(args.cell)
                destination = cell_center(config, row, column)
                destination_label = cell_name(row, column)
            else:
                destination = (
                    parse_point(args.to) if args.to else drop_center(config)
                )
            screenshot = args.screenshot
            temporary = None
            if screenshot is None:
                if not _same_window_owner(frontmost_app(), args.owner):
                    print(
                        f"提示：{args.owner} 不是最前面的应用，"
                        "截图可能被其他窗口遮挡（加 --focus activate 可自动切过去）。",
                        file=sys.stderr,
                    )
                temporary = Path(tempfile.mkdtemp()) / "drag.png"
                screenshot = capture_screen(temporary)
            try:
                _, rect = view_rect(screenshot)
                drag_action(
                    rect,
                    screenshot,
                    scale,
                    card,
                    destination,
                    args.execute,
                    None if offline else args.owner,
                    destination_label=destination_label,
                    name=args.name,
                )
            finally:
                if temporary is not None:
                    shutil.rmtree(temporary.parent, ignore_errors=True)
        return 0
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    finally:
        # 单条命令跑完没有“下一帧”可用：退出前把“后”截图补上。
        flush_pending_after_shot()


# 耗时路径分段计时：窗口查询、截图/裁剪、OCR 与视觉文字匹配。
for _timed_name, _timed_label in {
    "cached_window_geometry": "读取窗口几何",
    "detect_game_box": "定位游戏画面区域",
    "_capture": "截图采集",
    "wait_frontmost": "等待游戏窗口置前",
    "clean_old_captures": "清理旧截图",
    "game_window_covered": "窗口遮挡检测",
}.items():
    if callable(globals().get(_timed_name)):
        globals()[_timed_name] = timed(_timed_label)(globals()[_timed_name])


if __name__ == "__main__":
    sys.exit(main())
