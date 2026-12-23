#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""状态模板判定（新方式）。

把 ``按规则归类/状态模板`` 的 28 套规则用于当前画面判断（通用“锦囊选择”
已拆分为两个选择模板，不再加载）：
  - 主判据：552×345 灰度图对 ``规则.npz`` 的 ``med``/``mask`` 掩码吻合度；
  - 备战四态特例：右侧“战斗统计”标题存在 → 战斗中；
  - 拍卖高卡：``config/auction_high.npz``（无高 / 五个高）；
  - 天赋选择颜色：三张卡徽章 HSV 投票 → 铜/银/金/装备系。

只负责“到底是什么画面”，返回 :class:`StateRuleResult`。
"""

from __future__ import annotations

import colorsys
import json
import re
from functools import lru_cache
from hashlib import sha256
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image
from wanxiangqi.geometry import LocatedPoint
from wanxiangqi_timing import timed

from wanxiangqi import login
from wanxiangqi.paths import ROOT
TEMPLATE_DIR = ROOT / "config" / "state_templates"
AUCTION_RULE = ROOT / "config" / "auction_high.npz"
MATCH_W, MATCH_H = 552, 345
MASK_DIFF = 25
# 2026-12-11 用户要求：画面判定分数下限从 85 降到 65。
STATE_THRESHOLD = 65.0
HIGH_THRESHOLD = 85.0
BATTLE_PANEL_THRESHOLD = 0.58
SPECIAL_EFFECT_MODAL_BOX = (200, 85, 350, 260)
SPECIAL_EFFECT_MODAL_THRESHOLD = 70.0
CLIENT_START_BUTTON_TEMPLATE_BOX = (372, 268, 489, 299)
CLIENT_START_BUTTON_SEARCH_BOX = (300, 220, 550, 340)
CLIENT_START_BUTTON_THRESHOLD = 0.82

# 模板名 → 程序内部状态。只映射局内/选择类；局外/结算交给旧流程点按钮。
STATE_MAP = {
    "备战": "备战",
    "天赋选择": "强化选择",
    "天赋牌背等待": "强化选择",
    "天赋选择后-天赋预览": "强化选择",
    "拍卖": "拍卖",
    "拍卖-开启": "拍卖",
    "拍卖-未开启": "拍卖",
    "拍卖完成": "拍卖",
    "拍卖等待": "拍卖",
    "锦囊选择": "备战",
    "锦囊使用后选择-选择英雄": "备战",
    "锦囊使用后选择-选择锦囊": "备战",
}


@dataclass
class StateRuleResult:
    label: str = "未识别"
    score: float = 0.0
    state: str | None = None
    shop_open: bool | None = None
    shop_locked: bool | None = None
    battle: bool | None = None
    talent_color: str | None = None
    auction_high: str | None = None
    selection_kind: str | None = None
    settlement_confirmed: bool = False
    close_point: tuple[float, float] | None = None
    start_point: tuple[float, float] | None = None
    reward_next_point: tuple[float, float] | None = None
    exit_point: tuple[float, float] | None = None
    watch_point: tuple[float, float] | None = None
    replay_point: tuple[float, float] | None = None
    replay_home_point: tuple[float, float] | None = None
    match_start_point: tuple[float, float] | None = None
    match_confirm_point: tuple[float, float] | None = None
    rank: str | None = None
    rank_progress: str | None = None
    high_scores: dict[str, float] = field(default_factory=dict)
    scores: dict[str, float] = field(default_factory=dict)
    loading_evidence: str | None = None
    template_bank: str | None = None

    @property
    def action_boxes(self):
        return {name: point.bbox for name, point in vars(self).items()
                if name.endswith("_point") and getattr(point,"bbox",None) is not None}

    def as_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "action_boxes": self.action_boxes,
            **({"loading_evidence": self.loading_evidence} if self.loading_evidence else {}),
            **({"match_start_point": self.match_start_point} if self.match_start_point is not None else {}),
            **({"match_confirm_point": self.match_confirm_point} if self.match_confirm_point is not None else {}),
            **({"reward_next_point": self.reward_next_point} if self.reward_next_point is not None else {}),
            **({"exit_point": self.exit_point} if self.exit_point is not None else {}),
            **({"replay_point": self.replay_point} if self.replay_point is not None else {}),
            **({"rank": self.rank, "rank_progress": self.rank_progress} if self.rank is not None else {}),
            **({"start_point": self.start_point} if self.start_point is not None else {}),
            **({"close_point": self.close_point} if self.close_point is not None else {}),
            "score": self.score,
            "state": self.state,
            "shop_open": self.shop_open,
            **({"shop_locked": self.shop_locked} if self.shop_locked is not None else {}),
            "battle": self.battle,
            "talent_color": self.talent_color,
            "auction_high": self.auction_high,
            "selection_kind": self.selection_kind,
            "high_scores": self.high_scores,
            **({"template_bank": self.template_bank} if self.template_bank else {}),
        }


_RULES: dict[str, tuple[np.ndarray, np.ndarray]] | None = None
_HIGH_RULES: dict[str, tuple[np.ndarray, np.ndarray]] | None = None
_PANEL: np.ndarray | None = None


def _load_rules() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    global _RULES
    if _RULES is not None:
        return _RULES
    rules: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    manifest_path = TEMPLATE_DIR / "manifest.json"
    names: list[str] = []
    try:
        names = list(json.loads(manifest_path.read_text("utf-8")).keys())
    except (OSError, json.JSONDecodeError):
        names = []
    if not names and TEMPLATE_DIR.is_dir():
        names = [p.name for p in TEMPLATE_DIR.iterdir() if p.is_dir()]
    for name in names:
        # 2026-12-06 用户要求把“锦囊选择”拆成“锦囊使用后选择-选择英雄/
        # 选择锦囊”。旧的通用模板与“选择锦囊”中位帧几乎相同，会把两者
        # 都抢成“锦囊选择”，所以不再加载。
        if name == "锦囊选择":
            continue
        path = TEMPLATE_DIR / name / "规则.npz"
        if not path.is_file():
            continue
        try:
            with np.load(path) as data:
                rules[name] = (
                    data["med"].astype(np.int16),
                    data["mask"].astype(bool),
                )
        except (OSError, ValueError, KeyError):
            continue
    _RULES = rules
    return rules


def _load_high_rules() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    global _HIGH_RULES
    if _HIGH_RULES is not None:
        return _HIGH_RULES
    rules: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    if AUCTION_RULE.is_file():
        try:
            grouped: dict[str, dict[str, np.ndarray]] = {}
            with np.load(AUCTION_RULE) as data:
                for key in data.files:
                    if "||" not in key:
                        continue
                    name, kind = key.split("||", 1)
                    grouped.setdefault(name, {})[kind] = data[key]
            for name, parts in grouped.items():
                if "med" not in parts or "mask" not in parts:
                    continue
                rules[name] = (
                    parts["med"].astype(np.int16),
                    parts["mask"].astype(bool),
                )
        except (OSError, ValueError):
            rules = {}
    _HIGH_RULES = rules
    return rules


def _title_edges(gray: np.ndarray) -> np.ndarray:
    pixels = gray.astype(np.float32)
    return pixels - cv2.GaussianBlur(pixels, (0, 0), 1.4)


def _load_panel() -> np.ndarray | None:
    global _PANEL
    if _PANEL is None:
        title = cv2.imread(str(TEMPLATE_DIR / "战斗统计标题.png"), cv2.IMREAD_GRAYSCALE)
        if title is None or title.shape != (54, 150):
            return None
        # 只保留四个字，去掉模板周围的背景。
        text = cv2.resize(title[7:44, 24:149], (63, 19), interpolation=cv2.INTER_AREA)
        _PANEL = _title_edges(text)
    return _PANEL


def _mask_score(gray: np.ndarray, med: np.ndarray, mask: np.ndarray) -> float:
    if gray.shape != med.shape or med.shape != mask.shape:
        return 0.0
    if not mask.any():
        return 0.0
    return float((np.abs(gray - med) <= MASK_DIFF)[mask].mean()) * 100.0


def _special_effect_modal_score(gray: np.ndarray, med: np.ndarray) -> float:
    """只比较特殊效果弹窗区域，避免黑色转场背景让整屏模板误命中。"""
    left, top, right, bottom = SPECIAL_EFFECT_MODAL_BOX
    return float(
        (np.abs(gray[top:bottom, left:right] - med[top:bottom, left:right])
         <= MASK_DIFF).mean()
    ) * 100.0


@lru_cache(maxsize=1)
def _client_start_button_template() -> np.ndarray | None:
    """启动客户端模板中的按钮内区，缓存一次避免每帧读图。"""
    path = TEMPLATE_DIR / "局外-启动客户端" / "样本.png"
    try:
        image = Image.open(path).convert("L").resize(
            (MATCH_W, MATCH_H), Image.Resampling.BOX
        )
    except OSError:
        return None
    left, top, right, bottom = CLIENT_START_BUTTON_TEMPLATE_BOX
    return np.asarray(image, dtype=np.uint8)[top:bottom, left:right].copy()


def _client_start_button_point(gray: np.ndarray) -> tuple[float, tuple[float, float]] | None:
    """在右下区域定位「启动游戏」按钮，返回模板分数和视口归一化中心点。"""
    template = _client_start_button_template()
    if template is None:
        return None
    left, top, right, bottom = CLIENT_START_BUTTON_SEARCH_BOX
    region = np.asarray(gray[top:bottom, left:right], dtype=np.uint8)
    if region.shape[0] < template.shape[0] or region.shape[1] < template.shape[1]:
        return None
    matches = cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED)
    _min_score, max_score, _min_point, max_point = cv2.minMaxLoc(matches)
    box_left = left + max_point[0]
    box_top = top + max_point[1]
    box_width, box_height = template.shape[1], template.shape[0]
    return float(max_score), LocatedPoint.from_pixels(
        (MATCH_W, MATCH_H),
        (box_left, box_top, box_left + box_width, box_top + box_height),
    )


def _has_single_talent_preview(view: Image.Image) -> bool:
    # 详情预览只有左卡槽有卡片底边；多个卡槽显示卡片时保留原来的选卡判定。
    card_area = view.convert("RGB").resize((MATCH_W, MATCH_H), Image.BOX)
    pixels = np.asarray(card_area, dtype=np.int16)[221:248]
    vertical_change = np.abs(pixels[2:] - pixels[:-2]).max(axis=2)
    left, middle, right = (
        float((vertical_change[:, start:end] >= 12).mean(axis=1).max())
        for start, end in ((120, 208), (235, 321), (355, 441))
    )
    return left >= 0.80 and max(middle, right) < 0.60


def _talent_color(view: Image.Image) -> str:
    arr = np.asarray(view.convert("RGB"))
    height, width = arr.shape[:2]
    votes: dict[str, int] = {}
    for old_x, old_y in ((662, 487), (1140, 487), (1602, 487)):
        x = round(old_x * width / 2206)
        y = round(old_y * height / 1380)
        half = max(20, round(70 * width / 2206))
        patch = arr[
            max(0, y - half) : min(height, y + half),
            max(0, x - half) : min(width, x + half),
        ].reshape(-1, 3).mean(axis=0) / 255.0
        h, s, _v = colorsys.rgb_to_hsv(*patch)
        h *= 360.0
        if s < 0.15:
            color = "银"
        elif 5 <= h <= 28 and s >= 0.25:
            color = "铜"
        elif 30 <= h <= 75 and s >= 0.25:
            color = "金"
        elif 180 <= h <= 250 and s >= 0.2:
            color = "装备系"
        else:
            color = "待确认"
        votes[color] = votes.get(color, 0) + 1
    best = max(votes, key=votes.get)
    return best if votes[best] >= 2 else "待确认"


def _battle_panel_visible(view: Image.Image, panel: np.ndarray) -> bool:
    width, height = view.size
    # 右上角标题区域按视口比例定位，统一到 1103×690 视口对应的像素尺寸。
    region = view.crop((
        round(width * 0.850), round(height * 0.160),
        round(width * 0.954), round(height * 0.235),
    )).convert("L").resize((115, 52), Image.BOX)
    edges = _title_edges(np.asarray(region))
    similarity = cv2.matchTemplate(edges, panel, cv2.TM_CCOEFF_NORMED).max()
    return bool(similarity >= BATTLE_PANEL_THRESHOLD)


def battle_stats_visible(view: Image.Image) -> bool:
    """右上展开的「战斗统计」标题，不包括常驻顶栏图标。"""
    if not (view.width >= 320 and view.height >= 180):
        return False
    panel = _load_panel()
    return panel is not None and _battle_panel_visible(view, panel)


# 备战/战斗的“稳定 UI”区域：顶栏、店牌区、锁/刷新、概率面板、准备/开战。
# 棋盘、备战席、左侧玩家列表、卡面详情会随地图皮肤/卡牌内容/战斗特效变化，
# 整帧掩码对比时会把 90 多分拖到 60 多分（实机蓝色玩具地图）。
STABLE_REGIONS = (
    (0.00, 1.00, 0.000, 0.060),  # 顶栏：商店展开/折叠都不会变
)
NEAR_PREP_THRESHOLD = 85.0
REFRESH_BAND = (0.72, 0.17, 0.16, 0.19)
READY_BAND = (0.78, 0.79, 0.22, 0.19)


def _weighted_mask_score(
    gray: np.ndarray, med: np.ndarray, mask: np.ndarray
) -> float:
    """只统计稳定 UI 区域的掩码吻合度（备战/战斗专用）。"""
    height, width = mask.shape
    hit = total = 0
    for x0, x1, y0, y1 in STABLE_REGIONS:
        sub_mask = mask[
            int(y0 * height) : int(y1 * height),
            int(x0 * width) : int(x1 * width),
        ]
        if not sub_mask.any():
            continue
        sub_gray = gray[
            int(y0 * height) : int(y1 * height),
            int(x0 * width) : int(x1 * width),
        ]
        sub_med = med[
            int(y0 * height) : int(y1 * height),
            int(x0 * width) : int(x1 * width),
        ]
        total += int(sub_mask.sum())
        hit += int((np.abs(sub_gray - sub_med) <= MASK_DIFF)[sub_mask].sum())
    return hit / total * 100.0 if total else 0.0


def _band_text(view: Image.Image, band: tuple[float, float, float, float]) -> str:
    try:
        from annotate_bench import read_visible_texts
    except Exception:
        return ""
    width, height = view.size
    x, y, w, h = band
    crop = view.crop(
        (
            int(width * x),
            int(height * y),
            int(width * (x + w)),
            int(height * (y + h)),
        )
    )
    try:
        readings = read_visible_texts(
            {"band": crop}, cjk_only=False, dedupe=True
        )["band"]
    except Exception:
        return ""
    return "".join(text for text, _left, _width in readings)


def _prep_ui_state(view: Image.Image) -> tuple[bool, bool]:
    """模糊帧里：(商店是否展开, 是否看到准备/开战按钮)。

    商店折叠时刷新按钮不显示，不能用“没读到刷新”直接判折叠，所以
    折叠/展开用 OCR 的刷新按钮文字决定；准备/开战按钮只用于确认这是
    备战/战斗画面（排除选择棋手、结算页等）。
    """
    refresh_text = _band_text(view, REFRESH_BAND)
    ready_text = _band_text(view, READY_BAND)
    shop_open = any(
        word in refresh_text
        for word in ("免费刷新", "临时刷新", "刷新")
    )
    ready = any(word in ready_text for word in ("准备", "开战"))
    return shop_open, ready


# 模板标签可能被相同背景抢占，用前景文字锚点细分这两对状态。
_SCENE_ANCHORS = {
    "局外-积分保护卡使用": ("reward_rules", "局外-翻牌-自动获奖规则"),
    "战斗结束-显示排名": ("waiting_for_players", "战斗结束-等其他玩家"),
}
_SCENE_ANCHOR_THRESHOLD = 0.80
RANKED_START = "局外-排位-开始游戏"
_RANKED_START_ANCHORS = ("ranked_tab", "ranked_start", "ranked_gold_v")
_RANKING_LABEL = "局外-结算-名次一览"
_RANK_SCORE_LABEL = "局外-结算-段位得分"
_RANK_BUTTON_KEYS = ("ranking_again", "ranking_again_mini", "rank_next", "rank_next_alt")
TOP_THREE_SETTLEMENT = "局外-结算-前三"
MATCH_START = "对局准备-对局开始"
_POPUP_LABELS = {"event": "局外-活动画面", "notice": "局外-公告画面", "settings": "系统设置画面"}
_POPUP_ANCHORS = ("event_page", "event_close", "notice_page", "notice_close", "settings_page", "settings_close")
_SHOW_TIME_ANCHORS = ("show_time_left", "show_time_right")
_TOP_THREE_ANCHORS = ("top_three_lights", "top_three_exit", "top_three_watch", "top_three_exit_single",
                      "third_medal_air", "third_medal_wide", "third_exit_wide", "third_watch_wide",
                      "third_medal_dual", "third_exit_blue", "third_watch_white",
                      "third_medal_border", "third_exit_border", "third_watch_border",
                      "third_exit_text", "third_watch_text", "third_exit_text_old", "third_watch_text_old",
                      "third_exit_text_border", "third_watch_text_border", "third_exit_single_glyph")
_SETTLEMENT_LABEL = "局外-结算选择"
ROUND_CONFIRMATION = "当前回合确认"
REVIEW_WAIT_STATES = frozenset(("局内-卡牌详情", "局内-过渡", "局内-棋盘", "局内-三选一待确认"))
_ROUND_ANCHORS = (
    "round_focus_left", "round_focus_right", "round_separator_left", "round_separator_right",
)
_EFFECT_FOOTERS_ALT = tuple(f"choice_effect_alt_{i}" for i in range(3))
HERO_FOUR_CHOICE = "锦囊使用后选择-英雄四选一"
_HERO_FOUR_FOOTERS = tuple(f"hero_four_{i}" for i in range(4))
_HERO_FOOTERS = tuple(f"choice_hero_{i}" for i in range(3))
_EQUIPMENT_FOOTERS = tuple(f"choice_equip_footer_{i}" for i in range(4))
_EQUIPMENT_DETAILS = tuple(f"choice_equipment_{i}" for i in range(4))
_CHOICE_LABELS = {
    "锦囊": "锦囊使用后选择-效果三选一",
    "英雄": "锦囊使用后选择-英雄三选一",
    "装备": "锦囊使用后选择-装备四选一",
}
_JINN_TYPE_ANCHORS = ("jinn_type_0", "jinn_type_1", "jinn_type_2")
_JINN_EFFECT_ANCHORS = ("jinn_effect_0", "jinn_effect_1", "jinn_effect_2")
_SHOP_CARD_LOCKS = tuple(f"shop_card_lock_{i}" for i in range(4))
_PREP_CONFIRM_ANCHORS = ("shop_lock", "shop_tiers", "board_portrait")
_BOARD_ANCHORS = {"board_controls": 0.78, "board_right_hud": 0.80, "board_deck_icon": 0.88}
_SETTLEMENT_KEYS = ("settle_exit", "settle_exit_dim", "settle_now", "settle_watch", *_BOARD_ANCHORS)


_MATCH_START_BUTTON = "match_start_button"
_MATCH_START_ALT = "match_start_button_mini"
_MATCH_ROOM_TITLE_ALT = "match_room_title_mini"
_MATCH_WAIT_TEXT = "match_wait_text"
_MATCH_CONFIRM_BUTTONS = ("match_confirm_button", "match_confirm_button_large")
_MATCH_ROOM_LABELS = ("局外-开始匹配", "局外-匹配中")
_MATCH_SUCCESS = "局外-匹配成功"
_PREGAME_LOADING = "对局准备-加载中"
_LOADING_FALLBACKS = frozenset({login.LOADING, _PREGAME_LOADING})


_EQUIPMENT_TALENT_ANCHORS = ("talent_equip_refresh", "talent_equip_left", "talent_equip_right")


@lru_cache(maxsize=1)
def _load_scene_anchors() -> dict[str, tuple[np.ndarray, tuple[int, int, int, int]]]:
    try:
        with np.load(TEMPLATE_DIR / "scene_anchors.npz") as data:
            return {
                key: (data[key], tuple(map(int, data[f"{key}_box"])))
                for key in (
                    *(name for name, _ in _SCENE_ANCHORS.values()),
                    "pregame_choice_title", "pregame_choice_icon", "pregame_choice_cancel", "choice_hero_1_foil", "choice_hero_2_foil", *_EQUIPMENT_TALENT_ANCHORS, *_RANK_BUTTON_KEYS, "ranking_home_mini", "reward_choose_title", "reward_next_button", "reward_next_alt_1", "reward_next_alt_2",
                    "reward_limit_title", "reward_limit_next", "reward_limit_air_title", "reward_limit_air_next",
                    _MATCH_START_BUTTON, _MATCH_START_ALT, _MATCH_ROOM_TITLE_ALT, _MATCH_WAIT_TEXT, *_MATCH_CONFIRM_BUTTONS,
                    *(f"talent_back_{v}_{i}" for v in ("large", "small") for i in range(3)),
                    *("outside_room_title", "outside_ranking_title", "outside_rank_score_title", "outside_rank_gold_medal", "outside_rank_next_glyph", "outside_ace_third_badge", "outside_ace_next_glyph", "outside_match_success_wait_title", "outside_match_success_wait_button"),
                    *_SETTLEMENT_KEYS, *_TOP_THREE_ANCHORS, *_SHOW_TIME_ANCHORS, *_POPUP_ANCHORS, "loading_bans", "home_controls", "home_start", *_RANKED_START_ANCHORS, *_ROUND_ANCHORS, *_PREP_CONFIRM_ANCHORS, *_SHOP_CARD_LOCKS, *_JINN_EFFECT_ANCHORS, *_JINN_TYPE_ANCHORS, *_HERO_FOOTERS, *(f"{key}_silver" for key in _HERO_FOOTERS), *_HERO_FOUR_FOOTERS, *_EFFECT_FOOTERS_ALT, *_EQUIPMENT_DETAILS, *_EQUIPMENT_FOOTERS, *(f"{key}_alt" for key in (*_EQUIPMENT_FOOTERS, *_HERO_FOOTERS)),
                )
                if key in data and f"{key}_box" in data
            }
    except (OSError, ValueError, KeyError):
        return {}


def _refine_scene_label(gray: np.ndarray, result: StateRuleResult) -> None:
    rule = _SCENE_ANCHORS.get(result.label)
    if rule is None:
        return
    key, refined_label = rule
    anchor = _load_scene_anchors().get(key)
    if anchor is None:
        return
    reference, (left, top, right, bottom) = anchor
    # 允许截图裁切产生的少量偏移。高通去掉棋盘底色和弹窗暗层。
    region = gray[top - 5:bottom + 5, left - 6:right + 6].astype(np.float32)
    region -= cv2.GaussianBlur(region, (0, 0), 2)
    similarity = float(cv2.matchTemplate(region, reference, cv2.TM_CCOEFF_NORMED).max())
    if similarity >= _SCENE_ANCHOR_THRESHOLD:
        result.label = refined_label


def _settlement_anchor(gray: np.ndarray, key: str) -> tuple[float, int]:
    anchor = _load_scene_anchors().get(key)
    if anchor is None:
        return 0.0, 0
    reference, (left, top, right, bottom) = anchor
    # 结算按钮在不同画幅内有上下偏移，棋盘工具栏靠近顶部。
    top = max(0, top - 18)
    region = _title_edges(gray[top:bottom + 20, max(0, left - 8):right + 8])
    _, score, _, location = cv2.minMaxLoc(
        cv2.matchTemplate(region, reference, cv2.TM_CCOEFF_NORMED)
    )
    return score, top + location[1]


def _refine_settlement_candidate(
    gray: np.ndarray, scores: dict[str, float]
) -> tuple[str, bool]:
    watch_score, watch_y = _settlement_anchor(gray, "settle_watch")
    if watch_score >= 0.67:
        for key, label in (
            ("settle_exit", _SETTLEMENT_LABEL),
            ("settle_exit_dim", _SETTLEMENT_LABEL),
            ("settle_now", "战斗结束-等其他玩家"),
        ):
            score, y = _settlement_anchor(gray, key)
            if score >= 0.65 and abs(y - watch_y) <= 4:
                return label, True

    if any(
        _settlement_anchor(gray, key)[0] >= threshold
        for key, threshold in _BOARD_ANCHORS.items()
    ):
        candidates = [name for name in scores if name.startswith("备战")]
        if candidates:
            return max(candidates, key=scores.__getitem__), False
    return "未识别", False


def _round_confirmation_score(gray: np.ndarray) -> float:
    anchors = _load_scene_anchors()
    if any(key not in anchors for key in _ROUND_ANCHORS):
        return 0.0

    scores = []
    for key in _ROUND_ANCHORS:
        ref, (left, top, right, bottom) = anchors[key]
        region = _title_edges(gray[top - 3:bottom + 3, left - 5:right + 5])
        scores.append(float(cv2.matchTemplate(region, ref, cv2.TM_CCOEFF_NORMED).max()))
    if min(scores[:2]) >= 0.63 and max(scores[2:]) >= 0.55:
        return round(min(min(scores[:2]), max(scores[2:])) * 100, 1)
    return 0.0


@lru_cache(maxsize=1)
def _load_reviewed_scenes() -> tuple[dict[str, str], tuple[str, ...], np.ndarray]:
    try:
        with np.load(TEMPLATE_DIR / "reviewed_scene_templates.npz") as data:
            exact = dict(zip(data["digests"].tolist(), data["labels"].tolist()))
            return exact, tuple(data["near_labels"].tolist()), data["near_gray"].astype(np.int16)
    except (OSError, ValueError, KeyError):
        return {}, (), np.empty((0, 60, 96), dtype=np.int16)


def _near_reviewed_scene(
    normalized: Image.Image, labels: tuple[str, ...], references: np.ndarray
) -> tuple[str, float] | None:
    if not labels:
        return None
    sample = np.asarray(normalized.resize((96, 60), Image.BOX), dtype=np.int16)
    delta = np.abs(references - sample)
    # 同时约束每个四分区，避免棋盘背景相同但前景弹窗不同。
    quadrants = delta.reshape(-1, 2, 30, 2, 48).mean(axis=(2, 4))
    eligible = np.flatnonzero(quadrants.max(axis=(1, 2)) <= 2.5)
    if not eligible.size:
        return None
    distances = quadrants.mean(axis=(1, 2))
    best = int(eligible[np.argmin(distances[eligible])])
    for i in eligible:
        if labels[i] != labels[best] and distances[i] - distances[best] < 0.5:
            return None
    return labels[best], round(100 * (1 - float(distances[best]) / 255), 1)


def _reviewed_scene_result(view: Image.Image, label: str, score: float) -> StateRuleResult:
    if label.startswith("备战-商店"):
        panel = _load_panel()
        battle = panel is not None and _battle_panel_visible(view, panel)
        return _board_result(label, score, {}, battle)
    result = StateRuleResult(
        label=label, score=score,
        state=label if label in REVIEW_WAIT_STATES else STATE_MAP.get(label),
        settlement_confirmed=label in (_SETTLEMENT_LABEL, "战斗结束-等其他玩家"),
    )
    if label.startswith("拍卖"):
        gray = np.asarray(view.convert("L").resize((MATCH_W, MATCH_H), Image.BOX), dtype=np.int16)
        _fill_auction_high(result, gray)
    if label.endswith("-选择英雄"):
        result.selection_kind = "英雄"
    elif label.endswith("-选择锦囊"):
        result.selection_kind = "锦囊"
    return result


def _folded_board_visible(view: Image.Image, gray: np.ndarray) -> bool:
    # 玩家工具栏、棋手头像均可见，且避开顶部卡组选框和商店过渡。
    top_hud = (
        _settlement_anchor(gray, "board_controls")[0] >= 0.80
        or _settlement_anchor(gray, "board_right_hud")[0] >= 0.82
    )
    bottom_hud = (
        _settlement_anchor(gray, "board_portrait")[0] >= 0.70
        or _settlement_anchor(gray, "board_deck_icon")[0] >= 0.94
    )
    return (
        top_hud and bottom_hud
        and _settlement_anchor(gray, "shop_lock")[0] < 0.38
        and _settlement_anchor(gray, "shop_tiers")[0] < 0.43
        and not _has_hero_card_row(view)
        and not _has_single_talent_preview(view)
    )


def folded_board_hud_visible(view: Image.Image) -> bool:
    """Independent upper/lower HUD anchors for board skins with weak layout votes."""
    gray = np.asarray(view.convert("L").resize((MATCH_W, MATCH_H), Image.Resampling.BOX), dtype=np.int16)
    return _folded_board_visible(view, gray)


def heartbeat_shop_icon_visible(view: Image.Image) -> bool:
    """Current-frame shop lock evidence; small cropped template, no text/scene search."""
    item = _load_scene_anchors().get("shop_lock")
    if item is None:
        return False
    _, (l,t,r,b) = item
    l,t,r,b = max(0,l-8),max(0,t-18),r+8,b+20
    pixels = tuple(round(v*scale) for v,scale in
                   zip((l,t,r,b),(view.width/MATCH_W,view.height/MATCH_H,
                                  view.width/MATCH_W,view.height/MATCH_H)))
    crop = view.crop(pixels).convert("L").resize((r-l,b-t),Image.Resampling.BOX)
    ref = item[0]
    _, score, _, _ = cv2.minMaxLoc(cv2.matchTemplate(
        _title_edges(np.asarray(crop)),ref,cv2.TM_CCOEFF_NORMED))
    return bool(score >= .80)


def _shop_proves_board(gray: np.ndarray) -> bool:
    # 商店锁只出现在展开的商店。刷新按钮文案随状态变化。
    return _settlement_anchor(gray, "shop_lock")[0] >= 0.80


def _refine_rank_screen(gray: np.ndarray, label: str) -> str:
    if label not in (_RANKING_LABEL, _RANK_SCORE_LABEL):
        return label
    anchors = _load_scene_anchors()
    region = _title_edges(gray[297:345, 410:552])
    scores = {
        key: float(cv2.matchTemplate(region, anchors[key][0], cv2.TM_CCOEFF_NORMED).max())
        for key in _RANK_BUTTON_KEYS if key in anchors
    }
    # 两个白色按钮外观接近，结合字形和宽度，并要求对另一类有足够优势。
    again = max(scores.get("ranking_again", 0.0), scores.get("ranking_again_mini", 0.0))
    next_step = max(scores.get("rank_next", 0.0), scores.get("rank_next_alt", 0.0))
    if next_step >= 0.58 and next_step - again >= 0.12:
        return _RANK_SCORE_LABEL
    if again >= 0.75 and again - next_step >= 0.12:
        return _RANKING_LABEL
    return label


HERO_CARD_CHOICE = "锦囊使用后选择-选择英雄"
PREGAME_CHARACTER_CHOICE = "对局准备-角色选择"


@lru_cache(maxsize=1)
def _load_character_confirm() -> np.ndarray | None:
    path = TEMPLATE_DIR / "棋手选择确认按钮.png"
    if not path.is_file():
        return None
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    return _title_edges(image) if image is not None else None


_THREE_CHOICE_SLOTS = ((114, 208), (231, 322), (346, 438))
_FOUR_CHOICE_SLOTS = ((55, 96), (170, 266), (286, 382), (459, 498))


def _has_hero_card_row(view: Image.Image) -> bool:
    return _has_choice_card_row(view, _THREE_CHOICE_SLOTS)


def _has_choice_card_row(
    view: Image.Image, slots: tuple[tuple[int, int], ...], coverage: float = 0.65
) -> bool:
    # 检查卡片底边是否齐平。四选一额外取三选一布局之外的两个外侧区域。
    image = view.convert("RGB").resize((MATCH_W, MATCH_H), Image.BOX)
    pixels = np.asarray(image, dtype=np.int16)[145:169]
    vertical_change = np.abs(pixels[2:] - pixels[:-2]).max(axis=2)
    slot_edges = [
        (vertical_change[:, left:right] >= 12).mean(axis=1)
        for left, right in slots
    ]
    return bool((np.min(slot_edges, axis=0) >= coverage).any())


def _refine_hero_choice(view: Image.Image, gray: np.ndarray, label: str) -> str:
    if not label.startswith("锦囊使用后选择"):
        return label
    if _has_hero_card_row(view):
        return label
    confirm = _load_character_confirm()
    if confirm is not None:
        # 小小英雄页底部的「全部」图标和右下「确定」按钮相邻。
        region = _title_edges(gray[274:345, 410:552])
        score = cv2.matchTemplate(region, confirm, cv2.TM_CCOEFF_NORMED).max()
        if score >= 0.55:
            return PREGAME_CHARACTER_CHOICE
    return "未识别" if label == HERO_CARD_CHOICE else label


def _board_result(
    label: str, score: float, scores: dict[str, float], battle: bool
) -> StateRuleResult:
    shop_open = "商店展开" in label
    return StateRuleResult(
        label=(
            f"备战-商店{'展开' if shop_open else '折叠'}-"
            f"{'战斗中' if battle else '备战中'}"
        ),
        score=score,
        state="战斗" if battle else "备战",
        shop_open=shop_open,
        battle=battle,
        scores=scores,
    )


def _fill_auction_high(result: StateRuleResult, gray: np.ndarray) -> None:
    high_rules = _load_high_rules()
    if high_rules:
        high_scores = {
            name: round(_mask_score(gray, med, mask), 1)
            for name, (med, mask) in high_rules.items()
        }
        high_best = max(high_scores, key=high_scores.get)
        result.high_scores = high_scores
        result.auction_high = (
            high_best
            if high_scores[high_best] >= HIGH_THRESHOLD
            else "未定"
        )


def _choice_footer_score(gray: np.ndarray, key: str) -> float:
    anchor = _load_scene_anchors().get(key)
    if anchor is None:
        return 0.0
    ref, (left, top, right, bottom) = anchor
    region = _title_edges(gray[top - 2:bottom + 2, left - 3:right + 3])
    return float(cv2.matchTemplate(region, ref, cv2.TM_CCOEFF_NORMED).max())


def _has_effect_choice_footer(gray: np.ndarray) -> bool:
    has_effect_text = any(
        _choice_footer_score(gray, key) >= 0.73
        for key in (*_JINN_EFFECT_ANCHORS, *_EFFECT_FOOTERS_ALT)
    )
    effect_type_count = sum(
        _choice_footer_score(gray, key) >= 0.75 for key in _JINN_TYPE_ANCHORS
    )
    return has_effect_text or effect_type_count >= 2


def four_choice_foreground(view: Image.Image, gray: np.ndarray | None = None) -> bool:
    """A full four-slot choice row is foreground, not the board behind it.

    Reuse the physical action-card bounds detector (all eight sides and all
    four bottoms); the strict scene detector can miss one low-contrast side.
    Commercial shop cards must never become free-choice targets.
    """
    from wanxiangqi_action_regions import choice_card_layout
    if choice_card_layout(view) != (4, (0, 1, 2, 3)):
        return False
    if gray is None:
        gray = np.asarray(view.convert("L").resize((MATCH_W, MATCH_H), Image.BOX), dtype=np.int16)
    return not _shop_proves_board(gray)


def _jinn_choice_layouts(view: Image.Image, gray: np.ndarray) -> tuple[bool, bool]:
    # 先确认两侧卡边贯穿卡面，再用底边确认同一排。舞台和棋盘上的横线会干扰底边。
    if _shop_proves_board(gray):
        return False, False
    rgb = np.asarray(view.convert("RGB").resize((MATCH_W, MATCH_H), Image.BOX), dtype=np.int16)
    vertical_edges = np.abs(rgb[13:145, 2:] - rgb[13:145, :-2]).max(axis=2) >= 16

    def card_sides_present(bounds):
        return all(
            vertical_edges[:, x - 4:x + 4].mean(axis=0).max() >= 0.73
            for x in bounds
        )

    four = card_sides_present((49, 156, 164, 272, 280, 387, 395, 502))
    if four and _has_choice_card_row(view, _FOUR_CHOICE_SLOTS, coverage=0.24):
        return False, True
    if four_choice_foreground(view, gray):
        return False, True
    three = card_sides_present((107, 214, 222, 330, 338, 445))
    return three and _has_hero_card_row(view), False


def _loading_lineup_score(gray: np.ndarray) -> float:
    bans, _ = _settlement_anchor(gray, "loading_bans")
    if bans < .68:
        return 0.0

    edges = np.abs(gray[2:] - gray[:-2])
    slots = ((265, 338), (356, 431), (449, 522))
    votes = np.stack([(edges[:, left:right] >= 18).mean(axis=1)
                      for left, right in slots])
    # The current skin needs both rows plus the ban icon/text. The older screen
    # may place the outer edges farther apart; there all three columns must
    # corroborate every one of the four edges before using the softer ban score.
    hits = [(votes[:, y-4:y+4] >= .60).sum(axis=0).max()
            for y in (58, 166, 174, 282)]
    if bans >= .72 and min(hits) >= 2 and max(hits) == 3:
        return round(bans * 100, 1)
    aligned = votes.min(axis=0)
    if all(aligned[lo:hi].max() >= .78
           for lo, hi in ((35, 66), (152, 169), (170, 192), (272, 306))):
        return round(bans * 100, 1)
    return 0.0


def _blank_loading_transition(gray: np.ndarray) -> bool:
    """A near-empty black transition, not merely a dark UI or card overlay."""
    return bool(gray.mean() <= 24 and gray.std() <= 9 and gray.max() <= 58)


def _popup_result(gray: np.ndarray) -> StateRuleResult | None:
    for kind, label in _POPUP_LABELS.items():
        page_score, _ = _settlement_anchor(gray, f"{kind}_page")
        if page_score < .80:
            continue
        match = _match_button(gray, f"{kind}_close", .80, pad_x=5, pad_y=5)
        if match:
            score, point = match
            return StateRuleResult(
                label=label, score=round(min(page_score, score) * 100, 1),
                close_point=point,
            )
    return None


def _ranked_start_result(view: Image.Image, gray: np.ndarray) -> StateRuleResult | None:
    tab, _ = _settlement_anchor(gray, "ranked_tab")
    if tab < .75:
        return None
    match = _start_control(gray, "ranked_start", "home_start")
    if match is None:
        return None
    score, point = match
    gold_v, _ = _settlement_anchor(gray, "ranked_gold_v")
    text = _band_text(view, (0.70, 0.607, 0.175, 0.04)).replace(" ", "").upper()
    rank_text = re.search(r"([一-龥]{2,8}[IVXⅠⅡⅢⅣⅤ]+)", text)
    progress = re.search(r"(\d+)[/／](\d+)", text)
    rank = "荣耀黄金V" if gold_v >= 0.90 else rank_text.group(1) if rank_text else None
    return StateRuleResult(
        label=RANKED_START, score=round(min(tab, score) * 100, 1),
        start_point=point, rank=rank,
        rank_progress=f"{progress[1]}/{progress[2]}" if progress else None,
    )


def _start_control(gray, primary, alternate):
    """大厅和排位页均会出现两种开始按钮，页面身份由各自的独立控件确认。"""
    return (_match_button(gray, primary, .80, pad_y=8)
            or _match_button(gray, alternate, .80, pad_y=8))


def _home_result(gray: np.ndarray) -> StateRuleResult | None:
    controls, _ = _settlement_anchor(gray, "home_controls")
    if controls < .75:
        return None
    # 两种大厅复用同一文案。只有大厅控件已确认，才在右下角匹配第二种字形。
    match = _start_control(gray, "home_start", "ranked_start")
    if match is None:
        return None
    score, point = match
    return StateRuleResult(label="局外-大厅-开始游戏",
                           score=round(min(controls, score) * 100, 1),
                           start_point=point)


TALENT_BACK_WAIT = "天赋牌背等待"


def _talent_back_result(gray):
    """Three independently matched medallions prove a face-down talent panel."""
    for variant in ("large", "small"):
        # Check the central card first. Ordinary board frames exit after two
        # tiny ROI matches, without whole-card OCR or additional captures.
        keys = [f"talent_back_{variant}_{i}" for i in (1, 0, 2)]
        scores = []
        for key in keys:
            value, _ = _settlement_anchor(gray, key)
            if value < .74:
                break
            scores.append(value)
        if len(scores) == 3:
            return StateRuleResult(label=TALENT_BACK_WAIT, state=STATE_MAP[TALENT_BACK_WAIT],
                                   score=round(min(scores)*100,1))
    return None


def talent_back_result(view):
    gray = np.asarray(view.convert("L").resize((MATCH_W, MATCH_H), Image.BOX), dtype=np.int16)
    return _talent_back_result(gray)


def _scene_button_point(
    gray: np.ndarray, key: str, threshold: float, x_offset: float = 0.0
) -> tuple[float, float] | None:
    match = _match_button(gray, key, threshold, x_offset=x_offset)
    return match[1] if match else None


def _match_button(gray, key, threshold, *, x_offset=0.0, pad_y=12, pad_x=8):
    """在预期位置附近寻找完整模板，保留本帧得分和实际命中边界。"""
    anchor = _load_scene_anchors().get(key)
    if anchor is None:
        return None
    ref, (left, top, right, bottom) = anchor
    x0, y0 = max(0, left - pad_x), max(0, top - pad_y)
    region = _title_edges(gray[y0:bottom + pad_y, x0:right + pad_x])
    _, score, _, (x, y) = cv2.minMaxLoc(
        cv2.matchTemplate(region, ref, cv2.TM_CCOEFF_NORMED)
    )
    if score < threshold:
        return None
    l,t=x0+x,y0+y
    r,b=l+ref.shape[1],t+ref.shape[0]
    return score, LocatedPoint.from_pixels((MATCH_W, MATCH_H), (l, t, r, b), x_offset=x_offset)


@lru_cache(maxsize=1)
def _paired_settlement_templates():
    path = ROOT / "config/state_templates/settlement_controls.npz"
    try:
        with np.load(path, allow_pickle=False) as archive:
            return {name:(archive[name],tuple(map(int,archive[name+"_bounds"])))
                    for name in archive.files if not name.endswith("_bounds")}
    except (OSError,KeyError,ValueError):
        return {}


def _paired_settlement_controls(view):
    """Report two independently matched full buttons on the same visual row."""
    templates = _paired_settlement_templates()
    if not templates:
        return None,None
    gray=np.asarray(view.convert("L").resize((720,450),Image.Resampling.BOX))
    matches={}
    for name,(ref,(l,t,r,b)) in templates.items():
        x0,y0=l-6,t-14
        search=gray[y0:b+14,x0:r+6]
        _,score,_,(x,y)=cv2.minMaxLoc(cv2.matchTemplate(search,ref,cv2.TM_CCOEFF_NORMED))
        l,t=x+x0,y+y0
        r,b=l+ref.shape[1],t+ref.shape[0]
        box=(l/720,t/450,r/720,b/450)
        matches[name]=(score,LocatedPoint(((l+r)/1440,(t+b)/900),box))
    # Keep original Air templates intact. A new Mini pair is evaluated
    # independently so mismatched exit/watch styles cannot authorize a click.
    variants = [("watch", [k for k in matches if k not in
                              {"watch", "watch_mini", "exit_mini"}]),
                ("watch_mini", ["exit_mini"])]
    valid = []
    for watch_key, exit_keys in variants:
        if watch_key not in matches:
            continue
        watch_score, watch = matches[watch_key]
        for key in exit_keys:
            if key not in matches:
                continue
            score, leave = matches[key]
            if (watch_score >= .86 and score >= .78 and leave[0] < watch[0]
                    and abs(watch[1]-leave[1]) <= .012):
                valid.append((min(score,watch_score),leave,watch))
    if valid:
        _, leave, watch = max(valid, key=lambda x:x[0])
        return leave,watch
    return None,None


def _third_place_settlement(view: Image.Image) -> StateRuleResult | None:
    # Rank 3 and reward-flip share the light wall. Do not use the light wall
    # as a prerequisite; the distinctive bronze 3 plus live exit is enough.
    gray = np.asarray(view.convert("L").resize((MATCH_W, MATCH_H), Image.BOX), dtype=np.int16)
    rank_score = max(_settlement_anchor(gray, key)[0]
                     for key in ("third_medal_air", "third_medal_wide",
                                 "third_medal_dual", "third_medal_border"))
    if rank_score < .80:
        return None
    # Single centered exit when spectating is no longer available.
    direct = _match_button(gray, "top_three_exit_single", .82, pad_y=20)
    if direct is not None:
        score, point = direct
        return StateRuleResult(label=TOP_THREE_SETTLEMENT,
                               score=round(100 * min(rank_score, score), 1),
                               settlement_confirmed=True, rank="第3名", exit_point=point)
    # Animated blue single-button border differs from earlier full button samples.
    # Require the independently matched rank-3 medal and only the actual exit glyph.
    if rank_score >= .90:
        glyph = _match_button(gray, "third_exit_single_glyph", .86, pad_y=6, pad_x=6)
        if glyph is not None:
            score, point = glyph
            return StateRuleResult(label=TOP_THREE_SETTLEMENT,
                                   score=round(100 * min(rank_score, score), 1),
                                   settlement_confirmed=True, rank="第3名", exit_point=point)
    # Left exit / right watch; both controls must agree on the same row.
    for exit_key, watch_key in (("third_exit_blue", "third_watch_white"),
                                ("third_exit_border", "third_watch_border"),
                                ("third_exit_wide", "third_watch_wide"),
                                ("top_three_exit", "top_three_watch")):
        leave = _match_button(gray, exit_key, .78, pad_y=20)
        watch = _match_button(gray, watch_key, .80, pad_y=20)
        if leave and watch and leave[1][0] < watch[1][0] and abs(leave[1][1] - watch[1][1]) < .025:
            return StateRuleResult(label=TOP_THREE_SETTLEMENT,
                                   score=round(100 * min(rank_score, leave[0], watch[0]), 1),
                                   settlement_confirmed=True, rank="第3名",
                                   exit_point=leave[1], watch_point=watch[1])
    # Stage-light animation changes the button's edge/background correlation.
    # Match the two actual text labels on a tightly bounded row, independently
    # from the animated borders; require strong rank-3 badge evidence as well.
    if rank_score >= .90:
        for exit_key, watch_key in (("third_exit_text", "third_watch_text"),
                                    ("third_exit_text_old", "third_watch_text_old"),
                                    ("third_exit_text_border", "third_watch_text_border")):
            leave = _match_button(gray, exit_key, .72, pad_y=8)
            watch = _match_button(gray, watch_key, .72, pad_y=8)
            if leave and watch and leave[1][0] < watch[1][0] and abs(leave[1][1] - watch[1][1]) < .012:
                return StateRuleResult(label=TOP_THREE_SETTLEMENT,
                                       score=round(100 * min(rank_score, leave[0], watch[0]), 1),
                                       settlement_confirmed=True, rank="第3名",
                                       exit_point=leave[1], watch_point=watch[1])
    return None


def paired_settlement(view: Image.Image) -> StateRuleResult | None:
    """Independently matched foreground controls outrank the background."""
    if (third := _third_place_settlement(view)) is not None:
        return third
    exit_point, watch_point = _paired_settlement_controls(view)
    if exit_point is None:
        return None
    return StateRuleResult(label=_SETTLEMENT_LABEL, settlement_confirmed=True,
                           exit_point=exit_point, watch_point=watch_point)


def _fixed_outside_point(key):
    """已校准的固定按钮范围；Air/Mini 使用归一化坐标。"""
    anchor = _load_scene_anchors().get(key)
    if anchor is None:
        return None
    return LocatedPoint.from_pixels((MATCH_W, MATCH_H), anchor[1])


# Only highly distinctive screen features with a uniquely placed action.
# The room title alone cannot distinguish Start from Waiting; a rank medal
# alone cannot distinguish the single/dual exit layout. Keep those checks.
_FIXED_OUTSIDE_SCENES = (
    ("outside_ranking_title", _RANKING_LABEL, "ranking_again", "replay_point"),
    ("outside_rank_score_title", _RANK_SCORE_LABEL, "outside_rank_next_glyph", "reward_next_point"),
    ("outside_rank_gold_medal", _RANK_SCORE_LABEL, "outside_rank_next_glyph", "reward_next_point"),
    ("outside_ace_third_badge", "局外-结算-王牌展示", "outside_ace_next_glyph", "reward_next_point"),
    ("reward_limit_air_title", "局外-翻奖励卡", "reward_limit_air_next", "reward_next_point"),
    ("reward_limit_title", "局外-翻奖励卡", "reward_limit_next", "reward_next_point"),
)


def local_outside_rule(view: Image.Image, *, infer_fixed: bool = False) -> StateRuleResult | None:
    """Identify actionable outside screens from local buttons and independent anchors."""
    if view.width < 320 or view.height < 180:
        return None
    gray = np.asarray(view.convert("L").resize((MATCH_W,MATCH_H), Image.BOX),dtype=np.int16)
    scores = {}
    def anchor_score(key):
        if key not in scores:
            scores[key] = _settlement_anchor(gray, key)[0]
        return scores[key]
    # Exact popup title plus close button; no generic X alone.
    popup = _popup_result(gray)
    if popup is not None:
        return popup
    if infer_fixed:
        # Return immediately from a strongly recognized unique screen. No
        # second button match or full-scene pass is needed for these layouts.
        for marker, label, button, field in _FIXED_OUTSIDE_SCENES:
            score = anchor_score(marker)
            if score >= .93:
                point = _fixed_outside_point(button)
                if point is not None:
                    return StateRuleResult(label=label, score=round(100*score,1),
                                           **{field:point})
    if (anchor_score("outside_match_success_wait_title") >= .84
            and _match_button(gray,"outside_match_success_wait_button",.82,pad_y=7,pad_x=7)):
        return StateRuleResult(label="局外-匹配成功-等待其他人")
    match = _match_success_result(gray)
    if match is not None:
        return match
    if max(anchor_score(key) for key in ("outside_room_title",_MATCH_ROOM_TITLE_ALT)) >= .80:
        if _match_button(gray,_MATCH_WAIT_TEXT,.84):
            return StateRuleResult(label="局外-匹配中")
        match = (_match_button(gray,_MATCH_START_BUTTON,.82) or
                 _match_button(gray,_MATCH_START_ALT,.84))
        if match:
            return StateRuleResult(label="局外-开始匹配",score=round(100*match[0],1),
                                   match_start_point=match[1])
    if anchor_score("outside_ranking_title") >= .80:
        match = (_match_button(gray,"ranking_again",.80) or
                 _match_button(gray,"ranking_again_mini",.83))
        if match:
            return StateRuleResult(label=_RANKING_LABEL,score=round(100*match[0],1),replay_point=match[1])
    for title,button in (("reward_limit_title","reward_limit_next"),("reward_limit_air_title","reward_limit_air_next"),("reward_choose_title","reward_next_button")):
        if anchor_score(title) >= .80:
            match=_match_button(gray,button,.80)
            if match:
                return StateRuleResult(label="局外-翻奖励卡",score=round(100*match[0],1),reward_next_point=match[1])
    # Same "下一步" text, but independent rank-score title or ACE medal
    # separates these from reward flips.
    for marker,label,key in (("outside_ace_third_badge","局外-结算-王牌展示","outside_ace_next_glyph"),
                             ("outside_rank_score_title",_RANK_SCORE_LABEL,"outside_rank_next_glyph")):
        if anchor_score(marker)>=.83:
            match=_match_button(gray,key,.85,pad_y=6,pad_x=6)
            if match:
                return StateRuleResult(label=label,score=round(100*match[0],1),reward_next_point=match[1])
    home = _home_result(gray)
    if home is not None:
        return home
    ranked = _ranked_start_result(view,gray)
    if ranked is not None:
        return ranked
    entry = login.locate(gray)
    if entry is not None:
        score, bounds = entry
        return StateRuleResult(label=login.LABEL, score=round(score*100,1),
                               start_point=LocatedPoint.from_pixels((MATCH_W,MATCH_H),bounds))
    client = _client_start_button_point(gray)
    if client is not None and client[0] >= CLIENT_START_BUTTON_THRESHOLD:
        return StateRuleResult(label="局外-启动客户端",score=round(client[0]*100,1),start_point=client[1])
    return None


def judge(view: Image.Image, *, settlement_checked: bool = False,
          prefer_bank: str | None = None, outside_checked: bool = False) -> StateRuleResult:
    if not settlement_checked:
        pair = paired_settlement(view)
        if pair is not None:
            return pair
    if not outside_checked and (outside := local_outside_rule(view)) is not None:
        return outside
    result = _judge(view, prefer_bank=prefer_bank) if prefer_bank is not None else _judge(view)
    if result.label == _RANK_SCORE_LABEL and result.reward_next_point is None:
        gray=np.asarray(view.convert("L").resize((MATCH_W,MATCH_H),Image.BOX),dtype=np.int16)
        for key in ("rank_next","rank_next_alt","outside_rank_next_glyph"):
            match=_match_button(gray,key,.82)
            if match is not None:
                result.reward_next_point=match[1]
                break
    if result.label == "局外-翻奖励卡" and result.reward_next_point is None:
        gray = np.asarray(view.convert("L").resize((MATCH_W, MATCH_H), Image.BOX), dtype=np.int16)
        for key in ("reward_next_button", "reward_next_alt_1", "reward_next_alt_2"):
            point = _scene_button_point(gray, key, 0.78)
            if point is not None:
                result.reward_next_point = point
                break
    if result.label == "未识别":
        gray = np.asarray(view.convert("L").resize((MATCH_W, MATCH_H), Image.BOX), dtype=np.int16)
        title = _settlement_anchor(gray, "pregame_choice_title")[0]
        cancel = _settlement_anchor(gray, "pregame_choice_cancel")[0]
        icon = _settlement_anchor(gray, "pregame_choice_icon")[0]
        evidence = min(max(title, cancel), icon)
        if evidence >= 0.83:
            result.label = PREGAME_CHARACTER_CHOICE
            result.score = round(100 * evidence, 1)
    settlement_labels = (TOP_THREE_SETTLEMENT, "局外-结算选择",
                         "战斗结束-显示排名", "战斗结束-等其他玩家")
    if result.label in (*settlement_labels, _RANKING_LABEL, *_MATCH_ROOM_LABELS, _MATCH_SUCCESS):
        gray = np.asarray(view.convert("L").resize((MATCH_W, MATCH_H), Image.BOX), dtype=np.int16)
        if result.label in settlement_labels:
            result.watch_point = _scene_button_point(gray, "top_three_watch", 0.82)
            paired_exit = _scene_button_point(gray, "top_three_exit", 0.78, x_offset=2.5)
            # In generic settlement layouts, confirm the matched left button
            # with the independent watch button at the same height.
            if (result.label == TOP_THREE_SETTLEMENT or
                (paired_exit and result.watch_point and abs(paired_exit[1]-result.watch_point[1])<.025)):
                result.exit_point = paired_exit
            if result.exit_point is None and result.watch_point is None:
                result.exit_point = _scene_button_point(gray,"top_three_exit_single",0.84)
        elif result.label == _RANKING_LABEL:
            result.replay_point = _scene_button_point(gray, "ranking_again", 0.75)
            if result.replay_point is None:
                result.replay_point = _scene_button_point(gray,"ranking_again_mini",0.80)
            if result.replay_point is not None:
                result.replay_home_point = _scene_button_point(gray,"ranking_home_mini",0.85)
        elif result.label in _MATCH_ROOM_LABELS:
            if _scene_button_point(gray, _MATCH_WAIT_TEXT, 0.78) is not None:
                result.label = "局外-匹配中"
            else:
                result.match_start_point = _scene_button_point(gray, _MATCH_START_BUTTON, 0.78)
                # The 2.0.2 ranked room has a larger Start label. Only use
                # this alternative with its independent ranked room title.
                if result.match_start_point is None:
                    if _settlement_anchor(gray, _MATCH_ROOM_TITLE_ALT)[0] >= 0.82:
                        result.match_start_point = _scene_button_point(gray, _MATCH_START_ALT, 0.82)
                if result.match_start_point is not None:
                    result.label = "局外-开始匹配"
        else:
            for key in _MATCH_CONFIRM_BUTTONS:
                point = _scene_button_point(gray, key, 0.78)
                if point is not None:
                    result.match_confirm_point = point
                    break
    if result.selection_kind in _CHOICE_LABELS and result.label != HERO_FOUR_CHOICE:
        result.label = _CHOICE_LABELS[result.selection_kind]
    return result


def _jinn_choice_result(
    view: Image.Image, gray: np.ndarray, three_cards: bool, four_cards: bool
) -> StateRuleResult | None:
    if three_cards:
        foil_score = min(
            _choice_footer_score(gray, key) for key in ("choice_hero_1_foil", "choice_hero_2_foil")
        )
        if foil_score >= 0.86:
            return _reviewed_scene_result(view, HERO_CARD_CHOICE, round(foil_score * 100, 1))
        if _has_effect_choice_footer(gray):
            return _reviewed_scene_result(view, "锦囊使用后选择-选择锦囊", 0.0)
        hero_confirmed = sum(
            max(_settlement_anchor(gray, key)[0],
                _choice_footer_score(gray, f"{key}_alt")) >= 0.78
            for key in _HERO_FOOTERS
        ) >= 2
        silver_footers = [
            _choice_footer_score(gray, f"{key}_silver") for key in _HERO_FOOTERS
        ]
        if hero_confirmed or (
            max(silver_footers) >= 0.88 and min(silver_footers) >= 0.60
        ):
            return _reviewed_scene_result(view, HERO_CARD_CHOICE, 0.0)

    if not four_cards:
        if three_cards:
            hero_score = max(
                _choice_footer_score(gray, key)
                for key in (*_HERO_FOOTERS, *(f"{key}_silver" for key in _HERO_FOOTERS))
            )
            effect_score = max(
                _choice_footer_score(gray, key)
                for key in (*_JINN_EFFECT_ANCHORS, *_EFFECT_FOOTERS_ALT, *_JINN_TYPE_ANCHORS)
            )
            kind = "英雄" if hero_score >= effect_score else "锦囊"
            return StateRuleResult(
                label=_CHOICE_LABELS[kind], state="备战", selection_kind=kind,
                score=round(max(hero_score, effect_score) * 100, 1),
            )
        return None

    equipment = [_settlement_anchor(gray, key)[0] for key in _EQUIPMENT_DETAILS]
    equipment_footers = [
        max(_choice_footer_score(gray, variant) for variant in (key, f"{key}_alt"))
        for key in _EQUIPMENT_FOOTERS
    ]
    equipment_score = max(min(equipment), min(equipment_footers))
    hero_score = max(_choice_footer_score(gray, key) for key in _HERO_FOUR_FOOTERS)
    effect_score = max(
        _choice_footer_score(gray, key)
        for key in (*_JINN_EFFECT_ANCHORS, *_EFFECT_FOOTERS_ALT, *_JINN_TYPE_ANCHORS)
    )
    kind = max(
        (("装备", equipment_score), ("英雄", hero_score), ("锦囊", effect_score)),
        key=lambda item: item[1],
    )[0]
    label = HERO_FOUR_CHOICE if kind == "英雄" else _CHOICE_LABELS[kind]
    score = {"装备": equipment_score, "英雄": hero_score, "锦囊": effect_score}[kind]
    return StateRuleResult(
        label=label, state="备战", score=round(score * 100, 1), selection_kind=kind
    )


def _judge(view: Image.Image, *, prefer_bank: str | None = None) -> StateRuleResult:
    """当前画面 → StateRuleResult（模板判定 + 稳定区加权 + 特例）。"""
    normalized = view.convert("L").resize((MATCH_W, MATCH_H), Image.BOX)
    gray = np.asarray(normalized, dtype=np.int16)
    rules = _load_rules()
    special_effect = rules.get("局外-选英雄前-特殊效果")
    modal_score = (
        _special_effect_modal_score(gray, special_effect[0])
        if special_effect is not None
        else 0.0
    )
    result = _judge_non_loading(view, normalized, gray, rules, modal_score, **(
        {"prefer_bank": prefer_bank} if prefer_bank is not None else {}))
    # A whole-frame guess of the entry screen without its entry control
    # is not positive evidence and must not suppress a real loading frame.
    if result.label == login.LABEL and result.start_point is None:
        result = StateRuleResult(score=result.score, scores=result.scores)
    if result.label != "未识别":
        return result

    # Loading is a fallback, never an early return that can hide an actual
    # confirmation, talent choice, or other recognized foreground.
    if login.loading(view):
        return StateRuleResult(label=login.LOADING, score=100.0,
                               loading_evidence="进度条与百分号")
    reviewed, _, _ = _load_reviewed_scenes()
    known_loading = reviewed.get(sha256(normalized.tobytes()).hexdigest())
    if known_loading in _LOADING_FALLBACKS:
        return StateRuleResult(label=known_loading, score=100.0,
                               loading_evidence="已核验的加载页样图")
    loading = _loading_lineup_score(gray)
    if loading:
        return StateRuleResult(label=_PREGAME_LOADING, score=loading,
                               loading_evidence="禁用提示与两排阵容卡边缘")
    if modal_score < SPECIAL_EFFECT_MODAL_THRESHOLD and _blank_loading_transition(gray):
        return StateRuleResult(label=_PREGAME_LOADING, score=100.0,
                               loading_evidence="接近纯黑的转场")
    return result


@lru_cache(maxsize=1)
def _match_success_title_template():
    rule = _load_rules().get(_MATCH_SUCCESS)
    if rule is None:
        return None
    # Stable title only: exclude the countdown and the row of player avatars.
    title = _title_edges(rule[0])[60:76, 250:302].copy()
    if title.std() < 1e-5:
        return None
    return title, cv2.resize(title, None, fx=1, fy=1.10)


def _match_success_result(gray: np.ndarray) -> StateRuleResult | None:
    titles = _match_success_title_template()
    if titles is None:
        return None
    region = _title_edges(gray[40:96, 231:321])
    title_score = max(float(cv2.matchTemplate(region, title, cv2.TM_CCOEFF_NORMED).max())
                      for title in titles)
    # The localized title and the central confirmation are independent cues.
    if title_score < .60:
        return None
    for key in _MATCH_CONFIRM_BUTTONS:
        match = _match_button(gray, key, .74, pad_y=24, pad_x=14)
        if match is not None:
            score, point = match
            return StateRuleResult(label=_MATCH_SUCCESS, score=round(100 * min(title_score, score), 1),
                                   match_confirm_point=point)
    return None


# Shared/transition templates are never filtered. Foreground controls and exact
# reviewed frames are checked before this whole-frame matching step as before.
def _template_group(name: str) -> str:
    if name in (_SETTLEMENT_LABEL, "局外-积分保护卡使用", "局外-选英雄前-特殊效果"):
        return "shared"
    if name.startswith(("局外-匹配", "局外-开始匹配", "局外-结算-", "局外-翻奖励卡")):
        return "outside"
    if name.startswith(("备战", "拍卖", "天赋选择", "锦囊使用后选择")):
        return "inside"
    return "shared"


def _score_template_banks(gray, rules, modal_score, preferred=None):
    eligible = {
        name: pair for name, pair in rules.items()
        if name not in _LOADING_FALLBACKS
        and (name != "局外-选英雄前-特殊效果"
             or modal_score >= SPECIAL_EFFECT_MODAL_THRESHOLD)
    }
    groups = {name: _template_group(name) for name in eligible}
    scores = {}

    def read(names):
        for name in names:
            if name not in scores:
                med, mask = eligible[name]
                scores[name] = round(_mask_score(gray, med, mask), 1)

    selected = "inside" if preferred in ("preparation", "auction") else preferred
    if selected in ("inside", "outside"):
        read(name for name in eligible if groups[name] in (selected,"shared"))
        winner = max(scores, key=scores.get) if scores else None
        # The current frame must agree with the independent hint. Shared
        # foregrounds, ties, weak hits and phase disagreement are exhaustive.
        corroborated = winner is not None and (
            (preferred == "preparation" and winner.startswith("备战") and "战斗中" not in winner)
            or (preferred == "auction" and winner.startswith("拍卖"))
            or (preferred == "outside" and winner in _MATCH_ROOM_LABELS)
        )
        # Animated/shop board pixels can disagree with the full-frame median.
        # The existing independent shop-lock + tier + portrait proof establishes
        # board context, never phase; near-reviewed images still get their
        # all-reference check before the existing shop-board return.
        proved_shop_board = (
            preferred == "preparation" and winner is not None
            and winner.startswith("备战") and _shop_proves_board(gray)
        )
        if ((corroborated and scores[winner] >= HIGH_THRESHOLD) or proved_shop_board) and not any(
            score >= scores[winner] for n, score in scores.items() if groups[n] == "shared"
        ):
            return scores, selected
    # Restore manifest order so cross-group ties behave just as before.
    read(eligible)
    return {name:scores[name] for name in eligible}, "all"


def _judge_non_loading(view, normalized, gray, rules, modal_score, *, prefer_bank=None) -> StateRuleResult:
    if (backs := _talent_back_result(gray)) is not None:
        return backs
    match = _match_success_result(gray)
    if match is not None:
        return match
    entry = login.locate(gray)
    if entry is not None:
        score, (l, t, r, b) = entry
        return StateRuleResult(
            label=login.LABEL, score=round(score * 100, 1),
            start_point=LocatedPoint.from_pixels((MATCH_W, MATCH_H), (l, t, r, b)),
        )
    launch_button = _client_start_button_point(gray)
    if launch_button is not None and launch_button[0] >= CLIENT_START_BUTTON_THRESHOLD:
        score, point = launch_button
        return StateRuleResult(
            label="局外-启动客户端",
            score=round(score * 100.0, 1),
            start_point=point,
        )
    # 结算舞台的灯阵容易被卡牌布局误认，先确认专属退出按钮。
    lights, _ = _settlement_anchor(gray, "top_three_lights")
    if lights >= 0.75:
        exit_score, exit_y = _settlement_anchor(gray, "top_three_exit")
        watch_score, watch_y = _settlement_anchor(gray, "top_three_watch")
        if min(exit_score, watch_score) >= 0.78 and abs(exit_y - watch_y) <= 4:
            return StateRuleResult(
                label=TOP_THREE_SETTLEMENT,
                score=round(100 * min(lights, exit_score, watch_score), 1),
                settlement_confirmed=True,
            )
        single_exit = _scene_button_point(gray, "top_three_exit_single", 0.82)
        if single_exit is not None:
            return StateRuleResult(
                label=TOP_THREE_SETTLEMENT,
                score=round(100 * min(lights, 0.82), 1),
                settlement_confirmed=True,
            )
    # Monthly cap has both an older three-card layout and an empty-stage Air
    # layout. Match the title with its own live Next control, not the cards or
    # scene background; both pieces of evidence must be present.
    for title_key, button_key in (
        ("reward_limit_title", "reward_limit_next"),
        ("reward_limit_air_title", "reward_limit_air_next"),
    ):
        limit_title, _ = _settlement_anchor(gray, title_key)
        if limit_title >= 0.80:
            limit_next = _match_button(gray, button_key, 0.80)
            if limit_next is not None:
                score, point = limit_next
                return StateRuleResult(label="局外-翻奖励卡",
                                       score=round(100 * min(limit_title, score), 1),
                                       reward_next_point=point)
    if _settlement_anchor(gray, "reward_choose_title")[0] >= 0.78:
        next_point = _scene_button_point(gray, "reward_next_button", 0.78)
        if next_point is not None:
            return StateRuleResult(
                label="局外-翻奖励卡", reward_next_point=next_point,
            )
    equipment_talent_score = min(
        _settlement_anchor(gray, key)[0] for key in _EQUIPMENT_TALENT_ANCHORS
    )
    if equipment_talent_score >= 0.78:
        return StateRuleResult(
            label="天赋选择", score=round(equipment_talent_score * 100, 1),
            state=STATE_MAP["天赋选择"], talent_color="装备系",
        )
    three_cards, four_cards = _jinn_choice_layouts(view, gray)
    choice = _jinn_choice_result(view, gray, three_cards, four_cards)
    if choice is not None:
        return choice
    popup = _popup_result(gray)
    if popup is not None:
        return popup
    show_time = min(_settlement_anchor(gray, key)[0] for key in _SHOW_TIME_ANCHORS)
    if show_time >= 0.78:
        return StateRuleResult(label=MATCH_START, score=round(show_time * 100, 1))
    ranked = _ranked_start_result(view, gray)
    if ranked is not None:
        return ranked
    home = _home_result(gray)
    if home is not None:
        return home
    round_confirmation = _round_confirmation_score(gray)
    if round_confirmation:
        return StateRuleResult(
            label=ROUND_CONFIRMATION, score=round_confirmation, state=ROUND_CONFIRMATION
        )
    card_locks = sum(_choice_footer_score(gray, key) >= 0.78 for key in _SHOP_CARD_LOCKS)
    if card_locks >= 3:
        panel = _load_panel()
        battle = panel is not None and _battle_panel_visible(view, panel)
        result = _board_result("备战-商店展开", 0.0, {}, battle)
        result.shop_locked = True
        return result
    reviewed, reference_labels, references = _load_reviewed_scenes()
    known_label = reviewed.get(sha256(normalized.tobytes()).hexdigest())
    if known_label in _LOADING_FALLBACKS:
        known_label = None
    if known_label is not None and (
        not known_label.startswith("锦囊使用后选择") or three_cards
    ):
        return _reviewed_scene_result(view, known_label, 100.0)
    # Outside-room preference also needs fresh localized button evidence.
    if prefer_bank == "outside" and not any(_scene_button_point(gray, key, .86) is not None
                                            for key in (_MATCH_WAIT_TEXT, _MATCH_START_BUTTON)):
        prefer_bank = None
    scores, template_bank = _score_template_banks(gray, rules, modal_score, prefer_bank)
    if _settlement_anchor(gray, "pregame_choice_icon")[0] >= 0.83:
        scores.pop("天赋选择", None)
        scores.pop("天赋选择后-天赋预览", None)
    if not scores:
        return StateRuleResult()
    result = _interpret_template_scores(view, normalized, gray, rules, modal_score, scores,
                                        references, reference_labels, three_cards)
    result.template_bank = template_bank
    return result


def _interpret_template_scores(view, normalized, gray, rules, modal_score, scores,
                               references, reference_labels, three_cards):
    best = max(scores, key=scores.get)
    if scores[best] < STATE_THRESHOLD:
        near_match = _near_reviewed_scene(normalized, reference_labels, references)
        if near_match is not None and near_match[0] not in _LOADING_FALLBACKS and (
            not near_match[0].startswith("锦囊使用后选择") or three_cards
        ):
            return _reviewed_scene_result(view, *near_match)
    shop_board = _shop_proves_board(gray)
    if float(gray.mean()) < 40.0 and modal_score < SPECIAL_EFFECT_MODAL_THRESHOLD and not shop_board:
        # A nearly black image can score 90+ against a whole-frame mask.
        # Only admit the generic talent template if three card bottoms align.
        band = np.abs(gray[2:] - gray[:-2])[198:256]
        rims = np.stack([(band[:, x:x+65] >= 9).mean(axis=1) for x in (125, 240, 360)])
        talent = scores.get("天赋选择", 0.0)
        if talent >= STATE_THRESHOLD and (rims.min(axis=0) >= .68).any():
            return StateRuleResult(label="天赋选择", state=STATE_MAP["天赋选择"],
                                   score=talent, scores=scores, talent_color=_talent_color(view))
        return StateRuleResult(score=scores[best], scores=scores)
    if shop_board:
        panel = _load_panel()
        battle = panel is not None and _battle_panel_visible(view, panel)
        return _board_result("备战-商店展开", scores[best], scores, battle)
    if best == _SETTLEMENT_LABEL:
        refined, confirmed = _refine_settlement_candidate(gray, scores)
        if confirmed:
            return StateRuleResult(label=refined, score=scores[best],
                                   scores=scores, settlement_confirmed=True)
        if refined == "未识别":
            return StateRuleResult(score=scores[best], scores=scores)
        # 工具栏已确认是棋盘，备战模板只用来选商店展开/折叠。
        panel = _load_panel()
        battle = panel is not None and _battle_panel_visible(view, panel)
        return _board_result(refined, scores[refined], scores, battle)

    if scores[best] < STATE_THRESHOLD and best.startswith("备战") and _folded_board_visible(view, gray):
        panel = _load_panel()
        battle = panel is not None and _battle_panel_visible(view, panel)
        return _board_result("备战-商店折叠", scores[best], scores, battle)
    weighted = 0.0
    near_accepted = False
    battle_visible = False
    if best.startswith("备战"):
        panel = _load_panel()
        battle_visible = panel is not None and _battle_panel_visible(view, panel)
    # 整帧对不上（地图皮肤/战斗特效/卡面变化）但最佳模板仍是备战时，
    # 用稳定 UI 区域重算；只有看到对局按钮/战斗统计标题才采信。
    if scores[best] < STATE_THRESHOLD and best.startswith("备战"):
        prep_scores = {
            name: _weighted_mask_score(gray, med, mask)
            for name, (med, mask) in rules.items()
            if name.startswith("备战")
        }
        if prep_scores:
            weighted = max(prep_scores.values())
            if weighted >= NEAR_PREP_THRESHOLD:
                shop_open, ready_visible = _prep_ui_state(view)
                if battle_visible or shop_open or ready_visible:
                    # 商店展开/折叠不再依赖模板标签：折叠时店牌区是棋盘，
                    # 模板分不可靠，直接用刷新按钮文字判断。
                    best = (
                        f"备战-商店{'展开' if shop_open else '折叠'}-"
                        f"{'战斗中' if battle_visible else '备战中'}"
                    )
                    near_accepted = True
    normal_score = scores.get(best, 0.0)
    result = StateRuleResult(
        label=(
            best
            if (normal_score >= STATE_THRESHOLD or near_accepted)
            else "未识别"
        ),
        score=(
            normal_score
            if normal_score >= STATE_THRESHOLD
            else (weighted if near_accepted else normal_score)
        ),
        scores=scores,
    )
    if result.label == "未识别":
        return result
    _refine_scene_label(gray, result)
    result.label = _refine_rank_screen(gray, result.label)
    result.label = _refine_hero_choice(view, gray, result.label)
    if result.label.startswith("锦囊使用后选择") and not three_cards:
        return StateRuleResult(score=result.score, scores=scores)
    if result.label == "天赋选择" and _has_single_talent_preview(view):
        result.label = "天赋选择后-天赋预览"
    result.state = STATE_MAP.get(result.label)

    if result.label.startswith("备战"):
        return _board_result(result.label, result.score, scores, battle_visible)

    if result.label.startswith("拍卖"):
        _fill_auction_high(result, gray)

    if result.label == "天赋选择":
        result.talent_color = _talent_color(view)

    if result.label.endswith("-选择英雄"):
        result.selection_kind = "英雄"
    elif result.label.endswith("-选择锦囊"):
        result.selection_kind = "锦囊"

    return result


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json as _json

    parser = argparse.ArgumentParser(description="用状态模板判定一张游戏画面。")
    parser.add_argument("image", help="游戏视口截图（2206×1380 左右）")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    args = parser.parse_args(argv)
    view = Image.open(args.image).convert("RGB")
    result = judge(view)
    if args.json:
        print(_json.dumps(result.as_dict(), ensure_ascii=False, indent=1))
    else:
        print(
            f"{result.label}\t分数 {result.score:.1f}\t状态 {result.state or '-'}"
            f"\t商店 {'展开' if result.shop_open else '折叠' if result.shop_open is False else '-'}"
            f"\t战斗 {'是' if result.battle else '否' if result.battle is False else '-'}"
            f"\t天赋颜色 {result.talent_color or '-'}"
            f"\t选择类型 {result.selection_kind or '-'}"
            f"\t拍卖高卡 {result.auction_high or '-'}"
        )
    return 0


judge = timed("状态模板识别")(judge)


if __name__ == "__main__":
    raise SystemExit(main())
