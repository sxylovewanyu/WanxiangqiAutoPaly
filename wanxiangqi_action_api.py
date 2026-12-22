#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""万象棋动作库：所有游戏动作的唯一入口。

设计约定
--------
* **策略层只做决定**：``wanxiangqi_strategy.Player`` 决定“这一帧做哪个
  动作、点哪里”；本模块只负责“把动作发出去”。
* **一个动作一个函数**：每个函数都有中文注释，写清使用时机、参数含义和
  前置条件。新增动作时加在这里，不要在策略里直接调 ``_mouse``/``press_key``。
* **execute=False 只演练**：底层 ``wanxiangqi_actions`` 负责保证演练不发
  真实鼠标键盘事件；本模块不保存任何对局状态。
* **坐标全部归一化**：所有位置参数都是游戏视口内 0~1 的归一化坐标
  （``rect`` 是 ``Frame.rect``），只有本模块内部调用鼠标助手时才换算成
  屏幕点；策略层不再做 ``rect + 像素/scale`` 的坐标运算。

动作分组
--------
基础输入：click / press / drag
商店：open_shop / close_shop / refresh_shop / buy_shop_card / lock_shop /
      unlock_shop / upgrade_level
对战：deploy_bench_card / sell_to_zone / select_option / select_talent
装备：open_equipment_fan / choose_equipment / equip_component
拍卖：select_auction_card / place_bid / run_auction
对局：ready_for_battle / show_round_info / hide_round_info / close_popup
局外：find_text_button / click_text_button / click_screen_button
"""

from __future__ import annotations

import time
from functools import wraps
from inspect import signature
from typing import Any, Sequence

import numpy as np
from PIL import Image

from wanxiangqi.geometry import normalized_point
from wanxiangqi.text import normalize
import wanxiangqi_actions as wa
import wanxiangqi_frame_guard as frame_guard
import wanxiangqi_action_regions as action_regions
from wanxiangqi_timing import log_timing, trace_action, trace_stage


def _measure_action_api(function):
    """记录动作 API 整体耗时，包含卡牌定位、识别和底层输入。"""
    labels = {
        "click": "点击", "press": "按键", "drag": "拖拽",
        "open_shop": "展开商店", "close_shop": "收起商店",
        "refresh_shop": "刷新商店", "buy_shop_card": "购买商店卡",
        "lock_shop": "锁定商店", "unlock_shop": "解锁商店",
        "upgrade_level": "升级", "deploy_bench_card": "上阵备战席卡牌",
        "sell_to_zone": "出售备战席卡牌", "select_option": "选择卡牌",
        "select_talent": "选择天赋", "talent_choice": "识别并选择天赋",
        "select_effect_option": "选择效果卡", "use_card_with_selection": "使用锦囊并选择",
        "open_equipment_fan": "展开装备扇形", "choose_equipment": "选择成装",
        "equip_component": "穿戴装备", "select_auction_card": "选择拍卖卡",
        "place_bid": "拍卖出价", "run_auction": "拍卖流程",
        "ready_for_battle": "准备开战", "show_round_info": "显示回合情报",
        "hide_round_info": "关闭回合情报", "close_popup": "关闭弹窗",
        "click_text_button": "按文字点击", "click_screen_button": "点击页面按钮",
    }

    name = function.__name__
    fallback_label = labels.get(name, name)
    target = {
        "use_card_with_selection": wa.selection_action,
        "talent_choice": wa.talent_action,
        "run_auction": wa.auction_action,
    }.get(name, function)
    positional = tuple(p.name for p in signature(target).parameters.values()
                       if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD))

    @wraps(function)
    def wrapped(*args, **kwargs):
        positional_values = dict(zip(positional, args))
        label = (kwargs.get("label") or positional_values.get("label")
                 or kwargs.get("name") or positional_values.get("name") or fallback_label)
        execute = bool(kwargs.get("execute", positional_values.get("execute", False)))
        frame = kwargs.get("frame", positional_values.get("frame"))
        with trace_action(label, execute=execute, frame=frame, kind=f"接口/{fallback_label}") as trace:
            started = time.perf_counter()
            try:
                return trace.result(function(*args, **kwargs))
            finally:
                log_timing(f"动作接口耗时:{fallback_label} {time.perf_counter() - started:.3f}秒")
    return wrapped

# 结算/下一步按钮的文字定位范围：画面下半部。
TEXT_CLICK_BAND = (0.10, 0.68, 0.85, 0.28)


# ---------------------------------------------------------------------------
# 基础输入
# ---------------------------------------------------------------------------
def click(
    rect: tuple[float, float, float, float],
    point: tuple[float, float],
    label: str,
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
    wait: str | float | None = None,
    frame: Any = None,
    target_bbox=None,
    context_boxes=(),
    archive_label: str | None = None,
    exact_center: bool = False,
    verify_shop_name: bool = True,
) -> bool:
    """点击游戏画面上的一个归一化坐标。

    ``rect`` 是游戏视口在屏幕上的矩形（``Frame.rect``），``point`` 是画面内
    的 (x, y) 归一化坐标。``label`` 会写进动作日志和截图文件名，所以要用
    玩家看得懂的动作名（如“购买 猪八戒”“刷新商店”）。
    """
    # 用户可能刚拖动过窗口：用当前窗口位置重映射同一归一化坐标。
    rect = wa.rect_now(rect)
    source = getattr(frame,"view",None)
    if frame is not None and target_bbox is None:
        target_bbox=action_regions.button(frame,point,label,{})
    if frame is not None and target_bbox is not None:
        action_regions.register_dispatch(frame,label,point,target_bbox)
    shop = frame is not None and action_regions.is_shop_purchase(
        frame,label,target_bbox,require_title=verify_shop_name)
    if execute and label.startswith("购买 ") and not shop:
        raise frame_guard.ActionCancelled("帧验证取消：没有本帧已识别的牌名裁片")
    scope = (frame_guard.bind(source,(target_bbox,),(point,),geometry=rect,
                             context_boxes=context_boxes, archive_label=archive_label, exact_center=exact_center,
                             shop_purchase=label.removeprefix("购买 ") if shop else None,
                             verify_shop_name=verify_shop_name)
             if frame is not None else frame_guard.bind(None,(),()))
    with scope:
        wa.click_action(rect, point, label, execute, owner, detail=detail, wait=wait)
    return True


def press(
    action: str,
    label: str,
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
) -> bool:
    """按游戏快捷键。

    ``action`` 必须是 ``wa.KEY_SHORTCUTS`` 里的键：
    toggle_shop(空格) / refresh_shop(D) / lock_shop(Q) / upgrade(W) /
    ready(G) / dismiss(ESC) / blank(空格+ESC) / round_info(L)。
    """
    wa.press_key(action, execute, label, owner, detail)
    return True


def drag(
    rect: tuple[float, float, float, float],
    start: tuple[float, float],
    end: tuple[float, float],
    label: str,
    *,
    execute: bool,
    owner: str | None,
    seconds: float | None = None,
    record: str | None = None,
    detail: str = "",
    frame: Any = None,
    target_boxes=None,
    board_exit=False,
    verify_destination=True,
) -> bool:
    """按住起点拖到终点（起点/终点都是归一化坐标）。

    ``rect`` 是游戏视口在屏幕上的矩形（``Frame.rect``）；本函数内部统一
    换算成屏幕点再发鼠标事件，调用方不再自己做 ``rect + pixel/scale``。
    ``record`` 可覆盖动作日志里的原文；默认写成
    “拖拽: drag (x,y) → drop (x,y)”。拖拽时长默认 ``wa.DRAG_SECONDS``。
    """
    # 拖动窗口后仍按当前窗口位置换算，避免拖到旧坐标。
    with trace_stage("拖拽/窗口几何与坐标"):
        rect = wa.rect_now(rect)
        start_point = normalized_point(rect, *start)
        end_point = normalized_point(rect, *end)
    if execute:
        # 起点/终点都在同一个游戏视口里,只查一次窗口归属就够了;
        # 每查一次要起一个 macOS 助手进程（约 60ms）。
        with trace_stage("拖拽/窗口归属检查"):
            wa._require_on_game(start_point, owner, label)
    wa._report(
        label,
        start_point,
        detail or f"→ 落点 ({end_point[0]:.0f}, {end_point[1]:.0f})",
    )
    if not execute:
        return False
    wa.record_command(
        record
        or (
            f"{label}: drag ({start_point[0]:.0f}, {start_point[1]:.0f}) → "
            f"drop ({end_point[0]:.0f}, {end_point[1]:.0f})"
        )
    )
    if frame is not None:
        for role,p,box in zip(("source","destination"),(start,end),target_boxes or ()):
            action_regions.register_dispatch(frame,f"{label}.{role}",p,box)
    scope = frame_guard.bind(getattr(frame,"view",None), target_boxes or (),
                             (start,end), geometry=rect,board_exit=board_exit) if frame is not None else frame_guard.bind(None,(),())
    with scope, trace_stage("拖拽/帧核验与原生输入"):
        wa._mouse(
            "drag",
            round(start_point[0]),
            round(start_point[1]),
            round(end_point[0]),
            round(end_point[1]),
            f"{(seconds if seconds is not None else wa.DRAG_SECONDS):.2f}",
        )
    return True


# ---------------------------------------------------------------------------
# 商店
# ---------------------------------------------------------------------------
def open_shop(*, execute: bool, owner: str | None) -> bool:
    """展开商店（空格）。商店已经展开时不要再按，空格是开关。"""
    return press("toggle_shop", "展开商店", execute=execute, owner=owner)


def close_shop(*, execute: bool, owner: str | None) -> bool:
    """收起商店（空格）。读战场/准备开战前用，避免商店挡住画面。"""
    return press("toggle_shop", "收起商店", execute=execute, owner=owner)


def refresh_shop(
    frame: Any,
    config: dict[str, Any],
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
) -> bool:
    """点右上角圆形“免费刷新/刷新”按钮。

    2026-12-04 实机：D 键不再触发刷新，所以统一点这个圆钮。调用方要先
    确认 ``shop_open`` 并且允许刷新（等级/能量/免费次数规则由策略判断）。
    """
    return click(
        frame.rect,
        wa.refresh_center(config),
        "刷新商店",
        execute=execute,
        owner=owner,
        detail=detail,
        frame=frame,
    )


def buy_shop_card(
    frame: Any,
    point: tuple[float, float],
    label: str,
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
    target_bbox=None,
) -> bool:
    """点击一张商店牌买下它。

    ``point`` 是牌位中心的归一化坐标（商店牌位由策略识别），不在商店展开
    状态时不要调用。
    """
    return click(
        frame.rect,
        point,
        label,
        execute=execute,
        owner=owner,
        detail=detail,
        frame=frame, target_bbox=target_bbox,
    )


def lock_shop(
    frame: Any,
    config: dict[str, Any],
    *,
    execute: bool,
    owner: str | None,
    label: str = "锁定商店",
    detail: str = "",
) -> bool:
    """点击右上角蓝色小锁，锁定商店保留下回合的牌。

    2026-12-07 实机：Q 快捷键不会真正锁店（日志“无变化”，下回合商店
    照样刷新），改回点击锁定按钮。锁定是开关，已锁时不要再点。
    """
    return click(
        frame.rect,
        wa.shop_lock_center(config),
        label,
        execute=execute,
        owner=owner,
        detail=detail,
        frame=frame, target_bbox=action_regions.configured(config,"regions","shop","toggle_button"),
    )


def unlock_shop(
    frame: Any,
    config: dict[str, Any],
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
) -> bool:
    """点击同一个锁定按钮解锁商店。只解我们自己锁的店。"""
    return lock_shop(
        frame,
        config,
        execute=execute,
        owner=owner,
        label="解锁商店",
        detail=detail,
    )


def upgrade_level(
    frame: Any,
    cost: str,
    *,
    execute: bool,
    owner: str | None,
) -> bool:
    """按 W 升级棋手等级。``cost`` 是升级按钮上的费用文字，只用于日志。"""
    return press(
        "upgrade", "升级", execute=execute, owner=owner, detail=f"费用 {cost}"
    )


# ---------------------------------------------------------------------------
# 备战席 / 战场
# ---------------------------------------------------------------------------
def deploy_bench_card(
    frame: Any,
    card: dict[str, Any],
    target: tuple[float, float] | None,
    config: dict[str, Any],
    *,
    execute: bool,
    owner: str | None,
    name: str,
    verify_destination: bool = True,
) -> bool:
    """把备战席的一张牌拖到战场（上阵/使用手牌）。

    ``card["centre"]`` 是名称行 OCR 给出的横向中心；起点归一化为
    ``(centre / 画面宽, hand_click_y)``。``target`` 是落点归一化坐标，
    不给就落到战场默认落点。商店展开时游戏会自动折叠，不用先收起。
    """
    start = (
        float(card["centre"]) / frame.view.width,
        wa.hand_click_y(config),
    )
    drop = target or wa.drop_center(config)
    drop_bbox = action_regions.board_cell(config,drop) if target else action_regions.configured(config,"regions","battlefield","drop_point")
    return drag(
        frame.rect,
        start,
        drop,
        f"拖拽 {name}",
        execute=execute,
        owner=owner,
        frame=frame,target_boxes=(action_regions.card_bounds(card),drop_bbox),
        verify_destination=verify_destination,
    )


def sell_to_zone(
    frame: Any,
    start: tuple[float, float],
    side_x: float,
    sell_y: float,
    label: str,
    *,
    execute: bool,
    owner: str | None,
    side: str,
) -> bool:
    """把一张牌/一个场上英雄拖到左/右侧出售区。

    起点 ``start`` 是归一化坐标（备战席卡牌中心或血条点），
    ``side_x``/``sell_y`` 是出售区归一化坐标，``side`` 只用于日志。
    """
    rect = wa.rect_now(frame.rect)
    start_point = normalized_point(rect, *start)
    end_point = normalized_point(rect, side_x, sell_y)
    return drag(
        rect,
        start,
        (side_x, sell_y),
        label,
        execute=execute,
        owner=owner,
        record=(
            f"{label}: drag ({start_point[0]:.0f}, {start_point[1]:.0f}) → "
            f"drop ({end_point[0]:.0f}, {end_point[1]:.0f}) ({side}侧出售区)"
        ),
        detail=f"({side}侧出售区)",
    )


def select_option(
    frame: Any,
    point: tuple[float, float],
    label: str,
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
    target_bbox=None,
    archive_label: str | None = None,
) -> bool:
    """点击锦囊/效果牌弹出的候选卡（选择英雄或选择锦囊）。"""
    return click(
        frame.rect,
        point,
        label,
        execute=execute,
        owner=owner,
        detail=detail,
        frame=frame, target_bbox=target_bbox, archive_label=archive_label,
    )


def _effect_choice_box(option):
    """Return the one observed card rect, never a union of candidate cards."""
    return action_regions.card_bounds(option)


def effect_choice_crop(view: Image.Image, option: dict[str, Any]) -> Image.Image:
    """Export the exact per-card ROI used for choice validation, without stitching."""
    box = _effect_choice_box(option)
    if box is None:
        raise frame_guard.ActionCancelled("锦囊选择取消：没有单张候选牌的完整边界")
    return view.crop(frame_guard.pixel_box(view.size, box))


def select_effect_option(
    frame: Any,
    option: dict[str, Any],
    config: dict[str, Any],
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
) -> bool:
    """Pick one recognized hero/effect card using only its own current-frame ROI."""
    box = _effect_choice_box(option)
    point = (float(option["centre"]) / frame.view.width,
             float(option.get("click_y", wa.selection_click_y(config))))
    if execute and (box is None or not frame_guard.contains(box, point)):
        raise frame_guard.ActionCancelled("锦囊选择取消：没有单张候选牌的完整边界")
    card_name = (option.get("match_name") or option.get("name")
                 or ((option.get("match") or {}).get("item") or {}).get("name") or option.get("text"))
    return select_option(frame, point, "选择卡牌", execute=execute, owner=owner,
                         detail=detail, target_bbox=box,
                         archive_label=f"选择卡牌 {card_name}" if card_name else None)


def select_talent(
    frame: Any,
    point: tuple[float, float],
    label: str,
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
    target_bbox=None,
) -> bool:
    """点击一张天赋牌。"""
    return click(
        frame.rect,
        point,
        label,
        execute=execute,
        owner=owner,
        detail=detail,
        frame=frame, target_bbox=target_bbox,
    )


def use_card_with_selection(*args: Any, **kwargs: Any) -> Any:
    """使用一张需要选目标/选奖励的牌（拖到战场 + 处理候选框）。

    拖拽起点、候选框识别、多选次数都封装在
    ``wanxiangqi_actions.selection_action``。
    """
    return wa.selection_action(*args, **kwargs)


def talent_choice(*args: Any, **kwargs: Any) -> Any:
    """三选一天赋（读候选 → 按策略排序 → 点击）。

    具体识别/排序在 ``wanxiangqi_actions.talent_action``；策略层只传
    回截函数和优先级配置。
    """
    return wa.talent_action(*args, **kwargs)


# ---------------------------------------------------------------------------
# 装备
# ---------------------------------------------------------------------------
def open_equipment_fan(
    frame: Any,
    point: tuple[float, float],
    label: str,
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
    target_bbox=None,
) -> bool:
    """点击场上英雄，打开它的成装/装备扇形。"""
    return click(
        frame.rect,
        point,
        label,
        execute=execute,
        owner=owner,
        detail=detail,
        frame=frame, target_bbox=target_bbox,
    )


def choose_equipment(
    frame: Any,
    point: tuple[float, float],
    label: str,
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
    target_bbox=None,
) -> bool:
    """点击扇形里选中的那件成装。"""
    return click(
        frame.rect,
        point,
        label,
        execute=execute,
        owner=owner,
        detail=detail,
        frame=frame, target_bbox=target_bbox,
    )


def equip_component(
    config: dict[str, Any],
    screenshot: Any,
    rect: tuple[float, float, float, float],
    scale: float,
    hero_point: tuple[float, float] | None,
    execute: bool,
    owner: str | None = None,
    *,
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
    """把基础装备拖到英雄身上（或点英雄合成成装）。

    ``hero_point`` 与 ``start`` 都是**归一化坐标**：``hero_point`` 是英雄
    席位，``start`` 是装备牌在备战席的位置。具体识别/合成规则在
    ``wanxiangqi_actions.equip_action``；这里负责归一化→屏幕点的换算。
    """
    rect = wa.rect_now(rect)
    start_point = (
        normalized_point(rect, *start) if start is not None else None
    )
    return wa.equip_action(
        config,
        screenshot,
        rect,
        scale,
        hero_point,
        execute,
        owner,
        hero=hero,
        name=name,
        destination_label=destination_label,
        option=option,
        default_type=default_type,
        start=start_point,
        hero_equip_types=hero_equip_types,
        **({"source_view":source_view,"source_bbox":source_bbox} if source_view is not None else {}),
    )


# ---------------------------------------------------------------------------
# 拍卖
# ---------------------------------------------------------------------------
def select_auction_card(
    frame: Any,
    centre: tuple[float, float],
    label: str,
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
    target_bbox=None,
) -> bool:
    """点击拍卖桌上的卡牌，让“出价”按钮出现。"""
    return click(
        frame.rect,
        centre,
        label,
        execute=execute,
        owner=owner,
        detail=detail,
        frame=frame, target_bbox=target_bbox,
    )


def place_bid(
    frame: Any,
    point: tuple[float, float],
    label: str,
    *,
    execute: bool,
    owner: str | None,
    detail: str = "",
    target_bbox=None,
) -> bool:
    """点击“出价”按钮。"""
    return click(
        frame.rect,
        point,
        label,
        execute=execute,
        owner=owner,
        detail=detail,
        frame=frame, target_bbox=target_bbox,
    )


def run_auction(*args: Any, **kwargs: Any) -> Any:
    """完整的拍卖动作（选牌→出价→跟价）。

    一轮拍卖需要连续读价/出价，封装在 ``wanxiangqi_actions.auction_action``；
    策略层只提供上限和回截函数。
    """
    return wa.auction_action(*args, **kwargs)


# ---------------------------------------------------------------------------
# 对局控制 / 弹窗
# ---------------------------------------------------------------------------
def ready_for_battle(label: str, *, execute: bool, owner: str | None) -> bool:
    """按 G 准备/开战。只在没有其他备战动作、商店已收起时调用。"""
    return press("ready", label, execute=execute, owner=owner)


def show_round_info(*, execute: bool, owner: str | None) -> bool:
    """按 L 显示回合情报（用来确认回合号是否变化）。"""
    return press("round_info", "显示回合情报", execute=execute, owner=owner)


def hide_round_info(*, execute: bool, owner: str | None) -> bool:
    """按 L 关闭回合情报。"""
    return press("round_info", "关闭回合情报", execute=execute, owner=owner)


def close_popup(label: str, *, execute: bool, owner: str | None) -> bool:
    """按 空格+ESC 点空白：关闭弹窗/天赋预览/阵容面板。

    点空白在备战里没有副作用；战斗/选择界面不要用它代替候选卡点击。
    """
    return press("blank", label, execute=execute, owner=owner)


# ---------------------------------------------------------------------------
# 局外：按屏幕文字找按钮
# ---------------------------------------------------------------------------
def find_text_button(
    view: Image.Image, words: Sequence[str], *, prefer_words: bool = False,
    band=TEXT_CLICK_BAND,
) -> tuple[str, tuple[float,float]] | None:
    """Return exact text identity and a measured button, when the border is visible."""
    width,height = view.size
    x,y,w,h = band
    left,top,right,bottom = (int(width*x),int(height*y),int(width*(x+w)),int(height*(y+h)))
    crop = view.crop((left,top,right,bottom))
    readings = wa.read_visible_texts({"band":crop},cjk_only=False,dedupe=False)["band"]
    ordered = {normalize(word):(i,word) for i,word in enumerate(words)}
    matches = []
    for text, rel_left, rel_width in readings:
        found = ordered.get(normalize(text))
        if found is None:
            continue
        index, label = found
        point = action_regions.text_target(view, crop, (left, top), rel_left, rel_width)
        if point is None:
            continue
        if point.bbox is None and label == "下一步":
            point = action_regions.next_pill(view, point)
        if point is not None and point.bbox is not None:
            matches.append((index, label, point))
    if not matches:
        return None
    _,label,point = min(matches,key=lambda x:x[0]) if prefer_words else matches[0]
    point.sibling_controls={word:p for _,word,p in matches if p.bbox is not None}
    return label,point


def click_text_button(
    frame: Any,
    words: Sequence[str],
    label: str,
    *,
    execute: bool,
    owner: str | None,
) -> str | None:
    """找到带指定文字的按钮并点击；返回命中的词，找不到返回 None。"""
    found = find_text_button(frame.view, tuple(words))
    if found is None:
        return None
    matched, point = found
    bbox = action_regions.button(frame,point,matched,{})
    if bbox is None or matched == "继续观战":
        return None
    click(
        frame.rect,
        point,
        label,
        execute=execute,
        owner=owner,
        detail=f"文字「{matched}」",
        frame=frame,target_bbox=bbox,
    )
    return matched


def click_screen_button(
    frame: Any,
    screen: dict[str, Any],
    *,
    execute: bool,
    owner: str | None,
    name: str,
) -> bool:
    """按 ``OUTSIDE_SCREENS`` 的配置点局外按钮。

    优先级：``text_click``（按文字定位）→ ``click``（配置坐标）。
    只负责点；结算记名次、同屏防连点等策略判断留在策略层。
    """
    words = screen.get("text_click")
    if words:
        return (
            click_text_button(
                frame,
                tuple(words),
                str(screen.get("label") or name),
                execute=execute,
                owner=owner,
            )
            is not None
        )
    point = screen.get("click")
    if point is None:
        return False
    return click(
        frame.rect,
        point,
        str(screen.get("label") or name),
        execute=execute,
        owner=owner,
        detail=str(screen.get("detail") or ""),
        frame=frame,target_bbox=action_regions.button(frame,point,str(screen.get("label") or name),{}),
    )


# 公共动作入口统一计时。用动作 API 耗时覆盖卡牌定位/读取/鼠标执行等全流程；
# 底层“动作执行耗时”仍保留，便于分辨是识别慢还是实际输入慢。
for _action_api_name in (
    "click", "press", "drag", "open_shop", "close_shop", "refresh_shop",
    "buy_shop_card", "lock_shop", "unlock_shop", "upgrade_level",
    "deploy_bench_card", "sell_to_zone", "select_option", "select_effect_option", "select_talent",
    "use_card_with_selection", "talent_choice", "open_equipment_fan", "choose_equipment",
    "equip_component", "select_auction_card", "place_bid", "run_auction",
    "ready_for_battle", "show_round_info", "hide_round_info", "close_popup",
    "click_text_button", "click_screen_button",
):
    globals()[_action_api_name] = _measure_action_api(globals()[_action_api_name])
