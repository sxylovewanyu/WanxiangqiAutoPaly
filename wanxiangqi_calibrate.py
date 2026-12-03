#!/usr/bin/env python3
"""战场席位校准：买一个英雄，逐格拖动并用截图验证 4×7 全部席位。

流程（用户 2026-11-16 指定，2026-11-28 修订）：

1. 备战席已经有英雄就直接用它，没有才买一个；
2. 关闭商店；
3. **场上已有的英雄保留不卖**，只把校准的这一只逐格移动；
4. 把它拖到第 1 行第 1 列，截图验证；
5. 依次拖到第 1 行第 2 列 … 第 4 行第 7 列，每移动一格截一张验证。

28 格全部验证通过才算校准完成：此时把“真正把英雄放进了该格”的落点写回
``config/coordinates.json`` 的 ``regions.battlefield.cells.centers``（原文件先
备份；``--no-write`` 可只出报告不改配置）。任何一格验证失败都会中止并保留
原配置不动，报告里记下失败的格子、落点和截图。

初步校准用的是现有 4×7 网格（按 ``主要画面截图/战场席位4行*7列.png`` 标定）。
拿到第 8 回合（商店展开）的实机截图后又核了一遍：地板横线在 y =
0.4758/0.5561/0.6454/0.743 左右，第 1 行的列边界在 x ≈ 0.205/0.279/0.361/
0.440/0.520/0.595/0.682/0.762，与配置里的席位中心相差都在 0.003 以内，
所以配置值可以直接当初值。

默认是演练：只截一帧、读画面、打印校准计划和每名场上英雄落在哪个格子，
不买牌、不拖拽。加 ``--execute`` 才真正操作；``--screenshot`` 可对已有截图
做离线检查（不能和 ``--execute`` 同时用）。

安全约定和主程序一致：目标不在 BlueStacks 上就拒绝点击（``_require_on_game``），
真正发出的每条鼠标指令都记进 ``日志/自动执行记录.log``，每个动作前后各存一张
游戏画面截图（``日志/动作截图/日期/``），每个格子的验证图另存到
``日志/校准截图/日期/``。只在“备战”阶段动手；战斗开始就中止。
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from PIL import Image, ImageDraw

import wanxiangqi_actions as wa
import wanxiangqi_strategy as ws

ROOT = Path(__file__).resolve().parent
VERIFY_DIR = ROOT / "日志" / "校准截图"
REPORT_PATH = ROOT / "config" / "cells_calibration.json"

# 校准时扫描血条的纵向范围：上界放宽到 0.33（第 1 行英雄的血条在 0.47 左右，
# 但模型高的英雄、上排的站姿会更高），下界停在备战席上沿（0.783）之前，
# 免得把备战席卡面上的绿色图标当成英雄（2026-11-16 第 8 回合截图里右下角
# 裴擒虎的悬浮提示就带着一条绿条）。
HERO_SCAN_TOP = 0.33
HERO_SCAN_BOTTOM = 0.783
# 血条中心 → 英雄脚底。实机截图量出来约 0.12；取 0.10 落在脚背附近，
# 既好拖也不至于把上排的英雄误吸到下一排（两排中心相距 0.08～0.10）。
HERO_BAR_OFFSET = 0.10

# 同一个英雄可能同时被“血条”和“召唤物/徽章旁的绿条”各识别一次，
# 半径内的点按一个英雄算。
CLUSTER_RADIUS = 0.055

SELL_ZONES = (("左", 0.033), ("右", 0.966))
SELL_Y = 0.842
BENCH_HERO_Y = wa.HAND_CLICK_Y


# ---------------------------------------------------------------------------
# 纯几何：聚类、最近席位、验证判定（离线也跑得动，测试直接调）
# ---------------------------------------------------------------------------


def aspect_ratio(size: tuple[int, int]) -> float:
    """归一化坐标的横纵换算比例（画面宽 / 高）。"""
    width, height = size
    return width / max(height, 1)


def point_distance(
    left: tuple[float, float], right: tuple[float, float], aspect: float
) -> float:
    """把 x 按画面宽高比缩放后的欧氏距离；沿 y 方向的“一格”≈0.08。"""
    dx = (left[0] - right[0]) * aspect
    dy = left[1] - right[1]
    return math.hypot(dx, dy)


def cluster_points(
    points: Iterable[tuple[float, float]],
    aspect: float,
    radius: float = CLUSTER_RADIUS,
) -> list[tuple[float, float, int]]:
    """把同一名英雄的多个血条读数合成一个点；返回 [(x, y, 读数个数)]。"""
    clusters: list[list[float]] = []
    for x, y in points:
        for cluster in clusters:
            count, cx, cy = cluster
            if math.hypot((x - cx) * aspect, y - cy) <= radius:
                total = count + 1
                cluster[0] = total
                cluster[1] = (cx * count + x) / total
                cluster[2] = (cy * count + y) / total
                break
        else:
            clusters.append([1.0, x, y])
    return [(cluster[1], cluster[2], int(cluster[0])) for cluster in clusters]


def cell_centers(config: dict[str, Any]) -> list[list[tuple[float, float]]]:
    """4×7 席位中心，``centers[row][column]``（下标 0 起）。"""
    cells = wa._region(config, "battlefield", "cells")
    rows, columns = int(cells["rows"]), int(cells["columns"])
    centres = cells["centers"]
    if len(centres) != rows or any(len(row) != columns for row in centres):
        raise RuntimeError(
            f"席位配置不是 {rows}×{columns}：{len(centres)} 行，"
            f"每行 {[len(row) for row in centres]} 列。"
        )
    return [
        [(float(point[0]), float(point[1])) for point in row] for row in centres
    ]


def nearest_cell(
    config: dict[str, Any],
    point: tuple[float, float],
    aspect: float,
    offset: tuple[float, float] = (0.0, 0.0),
) -> tuple[int, int, float]:
    """离 ``point`` 最近的席位（行、列从 1 起）和距离。

    ``offset`` 是“英雄落脚点 - 席位中心”的系统偏差（血条在头上、脚底在
    席位中心偏下）。用它在预期点之间比较，上排英雄就不会因为偏差被算到
    下一排。
    """
    best: tuple[int, int, float] | None = None
    for row_index, row in enumerate(cell_centers(config), start=1):
        for column_index, centre in enumerate(row, start=1):
            expected = (centre[0] + offset[0], centre[1] + offset[1])
            distance = point_distance(point, expected, aspect)
            if best is None or distance < best[2]:
                best = (row_index, column_index, distance)
    if best is None:
        raise RuntimeError("席位配置是空的。")
    return best


def calibration_cell_order(rows: int, columns: int) -> list[tuple[int, int]]:
    """逐格校准的顺序（用户 2026-11-28 指定）：

    1. 四个角（左上、右上、左下、右下）；
    2. 左右两侧（去掉四个角）；
    3. 其余格子按行、从左到右。

    角点先定住整张网格的范围，左右两侧再定住两边的透视，中间格子最后校准。
    """
    corners = [(1, 1), (1, columns), (rows, 1), (rows, columns)]
    sides = [(row, 1) for row in range(2, rows)] + [
        (row, columns) for row in range(2, rows)
    ]
    seen = set(corners) | set(sides)
    rest = [
        (row, column)
        for row in range(1, rows + 1)
        for column in range(1, columns + 1)
        if (row, column) not in seen
    ]
    return corners + sides + rest


def placement_ok(
    config: dict[str, Any],
    point: tuple[float, float],
    row: int,
    column: int,
    aspect: float,
    offset: tuple[float, float] = (0.0, 0.0),
    limit: float = 0.09,
) -> tuple[bool, tuple[int, int, float]]:
    """``point`` 处的英雄是不是站在第 ``row`` 行第 ``column`` 列。

    判定两层：最近的席位必须是目标席位；且到该席位的距离不能超过
    ``limit``（约一格）。单看“最近”在英雄根本没动、又恰好挨着目标格时
    不够；单看距离在偏差较大时又会误判。
    """
    hit = nearest_cell(config, point, aspect, offset)
    return (hit[0], hit[1]) == (row, column) and hit[2] <= limit, hit


def dynamic_clusters(
    points: Iterable[tuple[float, float]],
    known: Iterable[tuple[float, float, int]],
    aspect: float,
    radius: float = CLUSTER_RADIUS,
) -> list[tuple[float, float, int]]:
    """去掉和 ``known``（背景/上一帧就有）重合的点，只留新出现的。"""
    fresh: list[tuple[float, float, int]] = []
    for x, y, count in points:
        if any(
            math.hypot((x - kx) * aspect, y - ky) <= radius for kx, ky, _ in known
        ):
            continue
        fresh.append((x, y, count))
    return fresh


# ---------------------------------------------------------------------------
# 校准
# ---------------------------------------------------------------------------


@dataclass
class Observation:
    row: int
    column: int
    drop: tuple[float, float]
    detected: tuple[float, float] | None
    attempts: int
    ok: bool
    nearest: tuple[int, int, float] | None = None
    shot: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "row": self.row,
            "column": self.column,
            "drop": list(self.drop),
            "detected": list(self.detected) if self.detected else None,
            "attempts": self.attempts,
            "ok": self.ok,
            "nearest": list(self.nearest) if self.nearest else None,
            "screenshot": self.shot,
        }


@dataclass
class Calibration:
    execute: bool = False
    coordinates: Path = wa.COORDINATES
    retries: int = 3
    wait_seconds: float = 180.0
    write: bool = True
    cleanup: bool = False
    owners: str | None = None
    _sequence: int = 0
    _offset: tuple[float, float] = (0.0, 0.0)
    _offset_samples: list[tuple[float, float]] = field(default_factory=list)
    _bought: str = ""

    def __post_init__(self) -> None:
        self.config = wa.load_config(self.coordinates)
        self.owner = self.owners or (wa.WINDOW_OWNER if self.execute else None)
        self.rows, self.columns = self.shape()

    # -- 基础 -------------------------------------------------------------
    def shape(self) -> tuple[int, int]:
        cells = wa._region(self.config, "battlefield", "cells")
        return int(cells["rows"]), int(cells["columns"])

    def say(self, text: str) -> None:
        print(text, flush=True)

    def capture(self) -> ws.Frame:
        """截一帧游戏画面（不读整体状态，验证只需要血条/备战席高度）。"""
        return ws.Frame(self.execute, read_state=False)

    def state_of(self, view: Image.Image) -> tuple[int | None, str, dict[str, Any] | None]:
        rounds = ws.read_round(view)
        state, screen = ws.detect_state(view, rounds)
        return rounds, state, screen

    def aspect(self, view: Image.Image) -> float:
        return aspect_ratio(view.size)

    def click(self, point: tuple[float, float], label: str, detail: str = "") -> None:
        """点游戏画面里的一个归一化位置（演练只打印）。"""
        if not self.execute:
            self.say(f"演练：点击{label}（x={point[0]:.3f}, y={point[1]:.3f}）")
            return
        wa.click_action(
            self._rect(),
            point,
            f"校准：{label}",
            True,
            self.owner,
            detail=detail,
        )

    def _rect(self) -> tuple[float, float, float, float]:
        # 上一帧已经量过游戏画面框时就用它（和 Frame 的裁剪、识别同一块
        # 画面）；还没截过图才退回固定边距。
        bounds, scale = wa.cached_window_geometry()
        box = wa.cached_game_box(bounds, scale)
        if box is not None:
            return wa.box_rect(box, scale)
        return wa.content_rect(bounds, wa.TITLE_BAR_PT, wa.SIDEBAR_PT)

    def drag(
        self,
        start: tuple[float, float],
        end: tuple[float, float],
        label: str,
        detail: str = "",
    ) -> None:
        """把 ``start``（归一化）处的英雄拖到 ``end``（归一化）。"""
        rect = self._rect()
        start_point = wa.normalized_point(rect, *start)
        end_point = wa.normalized_point(rect, *end)
        if not self.execute:
            self.say(
                f"演练：拖拽{label} ({start[0]:.3f},{start[1]:.3f}) → "
                f"({end[0]:.3f},{end[1]:.3f})"
            )
            return
        wa._require_on_game(start_point, self.owner, f"校准：拖拽{label}")
        wa._require_on_game(end_point, self.owner, f"校准：{label}的落点")
        suffix = f"（{detail}）" if detail else ""
        wa.record_command(
            f"校准：拖拽 {label} ({start_point[0]:.0f},{start_point[1]:.0f}) → "
            f"({end_point[0]:.0f},{end_point[1]:.0f}){suffix}"
        )
        wa._mouse(
            "drag",
            round(start_point[0]),
            round(start_point[1]),
            round(end_point[0]),
            round(end_point[1]),
            f"{wa.DRAG_SECONDS:.2f}",
        )

    def drag_bench_card(
        self, frame: ws.Frame, card: dict[str, Any], end: tuple[float, float], label: str
    ) -> None:
        """从备战席卡牌拖到 ``end``（归一化）。"""
        start = (
            float(card["centre"]) / frame.view.width,
            BENCH_HERO_Y,
        )
        self.drag(start, end, label, detail=str(card.get("text") or ""))

    # -- 场地 -------------------------------------------------------------
    def hero_clusters(self, view: Image.Image) -> list[tuple[float, float, int]]:
        points = ws.board_heroes(
            view,
            top_fraction=HERO_SCAN_TOP,
            bottom_fraction=HERO_SCAN_BOTTOM,
            bar_offset=HERO_BAR_OFFSET,
        )
        return cluster_points(points, self.aspect(view))

    def battle_started(self, view: Image.Image) -> tuple[bool, float | None]:
        """备战席卡牌是否已经缩小下沉（战斗开始）。

        校准只能在备战阶段做：战斗里拖不动英雄。用和主程序一样的
        ``_bench_top`` 判据（大卡 ≈0.785，小卡 ≈0.87）。
        """
        import cv2
        import numpy as np

        hsv = cv2.cvtColor(np.asarray(view), cv2.COLOR_RGB2HSV)
        top = ws._bench_top(hsv)
        return (top is not None and top >= ws.BENCH_BATTLE_TOP), top

    # -- 第 0 步：等到安静的备战画面 --------------------------------------
    def wait_for_prep(self) -> ws.Frame:
        deadline = time.time() + self.wait_seconds
        announced: str | None = None
        while True:
            frame = self.capture()
            rounds, state, _screen = self.state_of(frame.view)
            battle, bench_top = self.battle_started(frame.view)
            if state == ws.STATE_PREP and not battle and rounds is not None:
                # 战斗回放/特效会盖在备战画面上：连拍两帧，血条数量一致才动手。
                time.sleep(0.8)
                again = self.capture()
                again_rounds, again_state, _ = self.state_of(again.view)
                again_battle, _ = self.battle_started(again.view)
                if (
                    again_rounds == rounds
                    and again_state == ws.STATE_PREP
                    and not again_battle
                    and len(self.hero_clusters(again.view))
                    == len(self.hero_clusters(frame.view))
                ):
                    self.say(
                        f"画面：第{rounds}回合 备战（场上英雄 "
                        f"{len(self.hero_clusters(again.view))} 名），开始校准"
                    )
                    return again
            label = f"第{rounds}回合 {state}" if rounds is not None else state
            if label != announced:
                announced = label
                self.say(f"当前是{label}，等安静的备战画面再校准…")
            if time.time() >= deadline:
                raise RuntimeError(
                    f"等了 {self.wait_seconds:.0f} 秒仍不是可以校准的备战画面"
                    f"（当前 {label}）；请在备战阶段、商店已收起时重跑。"
                )
            time.sleep(0.3)

    # -- 第 1 步：买一个英雄 ----------------------------------------------
    def shop_open(self, frame: ws.Frame) -> bool:
        return ws.shop_open(frame)

    def open_shop(self) -> ws.Frame:
        frame = self.capture()
        if self.shop_open(frame):
            return frame
        point = wa.region_center(wa._region(self.config, "shop", "expand_button"))
        self.click(point, "展开商店")
        deadline = time.time() + 6.0
        while time.time() < deadline:
            time.sleep(0.6)
            frame = self.capture()
            if self.shop_open(frame):
                self.say("商店已展开")
                return frame
        raise RuntimeError("点了展开商店，但右上没有出现“当前概率”条；先手动展开商店再试。")

    def hero_entries(self, frame: ws.Frame) -> list[dict[str, Any]]:
        catalogs = wa.load_catalogs()
        heroes: list[dict[str, Any]] = []
        for entry in ws.shop_entries(frame):
            match = wa._option_match(str(entry.get("text") or ""), catalogs)
            if not match or str(match.get("category") or "") != "英雄":
                continue
            item = match.get("item") or {}
            name = str(item.get("name") or "")
            if not name:
                continue
            heroes.append({"name": name, "x": float(entry["x"]), "text": entry["text"]})
        return heroes

    def bench_hero_names(self, frame: ws.Frame) -> set[str]:
        names: set[str] = set()
        for card in ws.bench_cards(frame, self.config):
            match = card.get("match") or {}
            if str(match.get("category") or "") != "英雄":
                continue
            name = str((match.get("item") or {}).get("name") or "")
            if name:
                names.add(name)
        return names

    def find_bench_hero(
        self, frame: ws.Frame, name: str
    ) -> dict[str, Any] | None:
        alias = wa.normalize(name)
        for card in ws.bench_cards(frame, self.config):
            match = card.get("match") or {}
            if str(match.get("category") or "") != "英雄":
                continue
            item = match.get("item") or {}
            card_name = str(item.get("name") or "")
            if card_name and (
                wa.normalize(card_name) == alias
                or wa.normalize(str(card.get("text") or "")) == alias
            ):
                return card
        return None

    def buy_hero(self, frame: ws.Frame) -> tuple[ws.Frame, str]:
        frame = self.open_shop()
        entries = self.hero_entries(frame)
        if not entries:
            raise RuntimeError(
                "商店里没认出英雄牌（可能这一轮全是装备/锦囊，或能量不够买不了）；"
                "刷新商店或换一回合再校准。"
            )
        on_bench = self.bench_hero_names(frame)
        choice = next(
            (entry for entry in entries if entry["name"] not in on_bench), entries[0]
        )
        self.say(
            "商店英雄："
            + "、".join(f"{entry['name']}（x={entry['x']:.3f}）" for entry in entries)
        )
        self.click(
            (choice["x"], ws.shop_click_y(frame.view)), f"购买 {choice['name']}"
        )
        if not self.execute:
            self.say(f"演练：会购买 {choice['name']}；--execute 时再核对备战席。")
            return frame, choice["name"]
        deadline = time.time() + 5.0
        while time.time() < deadline:
            time.sleep(0.6)
            frame = self.capture()
            if self.find_bench_hero(frame, choice["name"]) is not None:
                self.say(f"已买入 {choice['name']}（在备战席上）")
                self._bought = choice["name"]
                return frame, choice["name"]
        raise RuntimeError(
            f"点了商店里的 {choice['name']}，但备战席上一直没出现这张牌："
            "可能能量不够，或牌位被别的操作挡住了；未继续。"
        )

    # -- 第 2 步：关闭商店 ------------------------------------------------
    def close_shop(self, frame: ws.Frame) -> ws.Frame:
        if not self.shop_open(frame):
            return frame
        expand = wa.region_center(wa._region(self.config, "shop", "expand_button"))
        # 点空白会把天赋预览/阵容面板连同商店一起收起（见自动化流程.md），
        # 但先试能量按钮：它才是商店的开关。
        for attempt, point in enumerate((expand, (0.50, 0.75), expand), start=1):
            self.click(point, "关闭商店" if attempt == 1 else "点空白关闭商店")
            deadline = time.time() + 3.0
            while time.time() < deadline:
                time.sleep(0.5)
                frame = self.capture()
                if not self.shop_open(frame):
                    self.say("商店已关闭")
                    return frame
        raise RuntimeError(
            "商店关不上（能量按钮/点空白都没收起）：请手动收起商店后重跑。"
        )

    # -- 第 3 步：出售场上所有英雄 ----------------------------------------
    def field_heroes(self, view: Image.Image) -> list[tuple[float, float]]:
        return [(x, y) for x, y, _count in self.hero_clusters(view)]

    def clear_board(self, frame: ws.Frame) -> ws.Frame:
        self.say("出售场上英雄（只拖到左右两侧的出售区）")
        for attempt in range(16):
            heroes = self.field_heroes(frame.view)
            if not heroes:
                # 再拍一帧确认：血条消失需要一点点动画时间。
                time.sleep(0.5)
                again = self.capture()
                if not self.field_heroes(again.view):
                    self.say("场上已经没有英雄")
                    return again
                frame = again
                continue
            hero = heroes[0]
            before = len(heroes)
            zones, sell_y = wa.sell_zones(frame.view)
            sides = zones if hero[0] < 0.5 else tuple(reversed(zones))
            sold = False
            for side, x in sides:
                self.drag(hero, (x, sell_y), f"出售场上英雄（{side}侧）")
                if not self.execute:
                    sold = True
                    break
                after = self.capture()
                if self.battle_started(after.view)[0]:
                    raise RuntimeError("出售场上英雄时战斗开始了，校准中止。")
                if len(self.field_heroes(after.view)) < before:
                    self.say(f"已出售一名场上英雄（拖到{side}侧出售区）")
                    # 刚卖掉的那只血条还会淡出几帧：别拿旧坐标去拖下一只，
                    # 等动画结束重新截一张再找剩下的英雄。
                    time.sleep(0.6)
                    frame = self.capture()
                    sold = True
                    break
                frame = after
            if not sold:
                raise RuntimeError(
                    "场上英雄拖到左右出售区都没卖掉（可能这一局不允许出售，"
                    "或英雄清单读错了）；未继续，请先手动清空场上英雄。"
                )
        raise RuntimeError("连续出售 16 次后场上仍有英雄，停止校准。")

    # -- 第 4/5 步：逐格放置并截图验证 ------------------------------------
    def next_shot_path(self, row: int, column: int, attempt: int) -> Path:
        self._sequence += 1
        folder = VERIFY_DIR / time.strftime("%Y-%m-%d")
        folder.mkdir(parents=True, exist_ok=True)
        return folder / (
            f"{time.strftime('%H%M%S')}_{self._sequence:04d}_校准_"
            f"{row}-{column}_{attempt}.jpg"
        )

    def save_verification(
        self,
        view: Image.Image,
        row: int,
        column: int,
        target: tuple[float, float],
        observed: tuple[float, float] | None,
        ok: bool,
        attempt: int,
    ) -> Path:
        image = view.copy()
        draw = ImageDraw.Draw(image)
        width, height = image.size
        font = wa.load_font(22)

        def mark(point: tuple[float, float], colour: tuple[int, int, int]) -> None:
            x, y = point[0] * width, point[1] * height
            draw.ellipse([x - 11, y - 11, x + 11, y + 11], outline=colour, width=3)

        mark(target, (255, 200, 60))
        if observed is not None:
            mark(observed, (80, 220, 120) if ok else (255, 90, 90))
            draw.line(
                [
                    target[0] * width,
                    target[1] * height,
                    observed[0] * width,
                    observed[1] * height,
                ],
                fill=(200, 200, 200),
                width=2,
            )
        draw.text(
            (target[0] * width + 14, target[1] * height - 30),
            f"{row}-{column} {'通过' if ok else '未通过'}",
            fill=(80, 220, 120) if ok else (255, 90, 90),
            font=font,
        )
        path = self.next_shot_path(row, column, attempt)
        image.save(path, quality=90)
        return path

    def learn_offset(self, cell: tuple[int, int], detected: tuple[float, float]) -> None:
        centre = cell_centers(self.config)[cell[0] - 1][cell[1] - 1]
        self._offset_samples.append((detected[0] - centre[0], detected[1] - centre[1]))
        count = len(self._offset_samples)
        self._offset = (
            sum(sample[0] for sample in self._offset_samples) / count,
            sum(sample[1] for sample in self._offset_samples) / count,
        )

    def move_and_verify(
        self,
        frame: ws.Frame,
        row: int,
        column: int,
        start: tuple[float, float] | None,
        bench_card: dict[str, Any] | None,
        known: Sequence[tuple[float, float, int]] = (),
    ) -> tuple[Observation, ws.Frame]:
        """把英雄移到目标格并验证；``start`` 为 None 时从 ``bench_card`` 拖。

        ``known`` 是校准开始前场上已有的英雄血条：它们保留不卖，验证时先把
        这些固定位置剔掉，只在剩下的“新出现/新移动”血条里找正在校准的这只。
        """
        target = wa.cell_center(self.config, row, column)
        centre = cell_centers(self.config)[row - 1][column - 1]
        attempt_target = target
        observation = Observation(row, column, target, None, 0, False)
        current = start
        for attempt in range(1, self.retries + 2):
            if current is None:
                if bench_card is None:
                    raise RuntimeError("既没有场上英雄位置，也没有备战席卡牌，无法拖拽。")
                self.drag_bench_card(
                    frame, bench_card, attempt_target, f"上阵到第{row}行第{column}列"
                )
            else:
                # 血条检测点在血条下方 0.10（脚边）；直接按脚边拖，应用里
                # 有些英雄会按到地上、拖不动（1行2列实机）。往血条方向收回
                # 0.06（头/上半身）再按，命中单位本体。
                grab = (current[0], current[1] - 0.06)
                self.drag(
                    grab,
                    attempt_target,
                    f"移动到第{row}行第{column}列",
                    detail=f"第{row}行第{column}列",
                )
            if not self.execute:
                observation = Observation(
                    row, column, attempt_target, None, attempt, True
                )
                return observation, frame
            frame = self.capture()
            if self.battle_started(frame.view)[0]:
                shot = self.save_verification(
                    frame.view, row, column, attempt_target, None, False, attempt
                )
                raise RuntimeError(
                    f"校验第{row}行第{column}列时战斗开始了，校准中止"
                    f"（这一格的截图：{shot}）。请在备战阶段重跑。"
                )
            heroes = self.field_heroes(frame.view)
            if known:
                # 场上原有英雄保留不卖：把它们从血条里剔掉，剩下的才是
                # 正在校准的这只（第一格从备战席上阵、之后逐格移动）。
                fresh = dynamic_clusters(
                    self.hero_clusters(frame.view), known, self.aspect(frame.view)
                )
                if len(fresh) == 1:
                    observed = (fresh[0][0], fresh[0][1])
                elif fresh:
                    # 换位时旧英雄可能被挤走，出现多条新血条：取离目标格最近的
                    # 那条（校准的这只就在目标格）。
                    observed = min(
                        ((x, y) for x, y, _count in fresh),
                        key=lambda point: point_distance(
                            point, centre, self.aspect(frame.view)
                        ),
                    )
                else:
                    observed = None
            else:
                observed = heroes[0] if len(heroes) == 1 else None
            ok = False
            nearest = None
            if observed is not None:
                ok, nearest = placement_ok(
                    self.config, observed, row, column, self.aspect(frame.view),
                    self._offset if self._offset_samples else (0.0, 0.0),
                )
            shot = self.save_verification(
                frame.view, row, column, attempt_target, observed, ok, attempt
            )
            observation = Observation(
                row, column, attempt_target, observed, attempt, ok, nearest, str(shot)
            )
            if ok:
                self.learn_offset((row, column), observed)
                self.say(
                    f"第{row}行第{column}列：落点 ({attempt_target[0]:.3f},"
                    f"{attempt_target[1]:.3f}) → 英雄 ({observed[0]:.3f},"
                    f"{observed[1]:.3f})，验证通过"
                )
                return observation, frame
            # 没通过：如果英雄没动，重试同一落点；动了但落在别的格，就按
            # “目标中心 - 实际中心”把落点再推一格过去（初值标偏时用得上）。
            if observed is None:
                self.say(
                    f"第{row}行第{column}列：第 {attempt} 次落点后没找到唯一的英雄"
                    f"（找到 {len(heroes)} 个），重试"
                )
            else:
                moved = (
                    current is None
                    or point_distance(observed, current, self.aspect(frame.view))
                    > 0.02
                )
                if moved:
                    # 只走 70% 的差值：最右/最上一列一次推满容易把落点推出
                    # 棋盘边界，游戏会忽略这一拖、英雄留在原格（1行7列实测）。
                    attempt_target = (
                        attempt_target[0] + 0.7 * (centre[0] - observed[0]),
                        attempt_target[1] + 0.7 * (centre[1] - observed[1]),
                    )
                else:
                    # 英雄完全没动：多半是落点压到棋盘边界/右侧 UI，往画面
                    # 中心收 0.02 再试，不再原地重复同一个无效落点。
                    dx = -0.02 if attempt_target[0] > 0.5 else 0.02
                    dy = -0.02 if attempt_target[1] > 0.5 else 0.02
                    attempt_target = (attempt_target[0] + dx, attempt_target[1] + dy)
                self.say(
                    f"第{row}行第{column}列：英雄现在 ({observed[0]:.3f},"
                    f"{observed[1]:.3f})，最近的是第{nearest[0]}行第{nearest[1]}列"
                    f"（距 {nearest[2]:.3f}），"
                    + ("英雄没动，落点往中间收一点重试" if not moved else "调整落点后重试")
                )
                current = observed
        return observation, frame

    def walk_cells(
        self,
        frame: ws.Frame,
        bench_card: dict[str, Any],
        known: Sequence[tuple[float, float, int]] = (),
    ) -> tuple[list[Observation], bool]:
        observations: list[Observation] = []
        current: tuple[float, float] | None = None
        # 四个角 → 左右两侧 → 其余格子。
        for row, column in calibration_cell_order(self.rows, self.columns):
            observation, frame = self.move_and_verify(
                frame,
                row,
                column,
                current,
                bench_card if current is None else None,
                known,
            )
            observations.append(observation)
            if not observation.ok:
                self.say(
                    f"校准失败：第{row}行第{column}列没有验证通过"
                    f"（截图：{observation.shot or '未保存'}）"
                )
                return observations, False
            current = observation.detected or observation.drop
        return observations, True

    # -- 收尾 -------------------------------------------------------------
    def cleanup_hero(self) -> None:
        frame = self.capture()
        heroes = self.field_heroes(frame.view)
        if not heroes:
            return
        hero = heroes[0]
        zones, sell_y = wa.sell_zones(frame.view)
        sides = zones if hero[0] < 0.5 else tuple(reversed(zones))
        for side, x in sides:
            self.drag(hero, (x, sell_y), f"校准完成后出售英雄（{side}侧）")
            if not self.execute:
                return
            after = self.capture()
            if len(self.field_heroes(after.view)) < len(heroes):
                self.say("校准完成后已把英雄卖掉")
                return

    def write_result(
        self, observations: list[Observation], complete: bool, wrote: bool
    ) -> Path:
        result = {
            "schema": "wanxiangqi-cells-calibration/v1",
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "reference_size": self.config.get("reference_size"),
            "rows": self.rows,
            "columns": self.columns,
            "fully_verified": complete,
            "written_to_config": wrote,
            "centers": [
                list(point) for row in cell_centers(self.config) for point in row
            ],
            "observations": [observation.as_dict() for observation in observations],
        }
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(
            json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        return REPORT_PATH

    def apply_centers(self, observations: list[Observation]) -> Path | None:
        """把验证通过的落点写回配置；先备份原文件。"""
        if not self.write:
            return None
        path = Path(self.coordinates)
        backup = path.with_name(f"{path.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(path, backup)
        data = json.loads(path.read_text(encoding="utf-8"))
        cells = data["regions"]["battlefield"]["cells"]
        centres = [[list(observation.drop) for observation in observations[row * self.columns:(row + 1) * self.columns]] for row in range(self.rows)]
        cells["centers"] = centres
        cells["source"] = (
            "买一名英雄后逐格拖拽、每格截图验证 4×7 共 28 格全部通过"
            f"（{time.strftime('%Y-%m-%d %H:%M')}，wanxiangqi_calibrate.py）；"
            "上一版按 主要画面截图/战场席位4行*7列.png 标定"
        )
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        self.say(f"已写回配置：{path}（备份 {backup.name}）")
        return backup

    # -- 总流程 -----------------------------------------------------------
    def run(self) -> int:
        """真正跑一遍校准（只由 ``--execute`` 调用；演练走 describe_plan）。"""
        if not self.execute:
            raise RuntimeError("run() 只用于 --execute；演练请用 describe_plan。")
        frame = self.wait_for_prep()
        # 备战席已经有英雄就直接拿来校准：上一轮失败/重跑时不必再买一只，
        # 也避免备战席满员后买进来的牌掉进溢出格、在备战席上找不到。
        existing = sorted(self.bench_hero_names(frame))
        if existing:
            name = existing[0]
            self.say(f"备战席已有英雄 {name}，直接用它校准（不再买牌）")
        else:
            frame, name = self.buy_hero(frame)
        frame = self.close_shop(frame)
        # 不卖场上已有的英雄（用户 2026-11-28 的要求）：先记下它们的血条，
        # 逐格验证时只在“新出现/新移动”的血条里找正在校准的这只。
        known = self.hero_clusters(frame.view)
        if known:
            self.say(f"场上已有 {len(known)} 名英雄，保留不卖；只移动 {name} 逐格校准")
        bench_card = self.find_bench_hero(frame, name)
        if bench_card is None:
            bench_card = self.find_bench_hero(self.capture(), name)
        if bench_card is None:
            raise RuntimeError(f"备战席上找不到 {name}，无法上阵。")
        observations, complete = self.walk_cells(frame, bench_card, known)
        if complete:
            self.say(f"校准完成：{self.rows * self.columns} 格全部验证通过")
            backup = self.apply_centers(observations)
        else:
            self.say("校准未完成：配置没有改动。")
            backup = None
        report = self.write_result(observations, complete, backup is not None)
        self.say(f"校准报告：{report}")
        if complete and self.cleanup:
            self.cleanup_hero()
        elif complete:
            self.say("英雄留在第4行第7列；需要卖掉的话加 --cleanup，或手动出售。")
        return 0 if complete else 1


# ---------------------------------------------------------------------------
# 离线演练：对一张截图打印网格、英雄落点和逐格计划
# ---------------------------------------------------------------------------


def load_offline_view(path: Path, viewport: str | None) -> Image.Image:
    image = Image.open(path).convert("RGB")
    if viewport:
        try:
            x, y, width, height = (float(value) for value in viewport.split(","))
        except ValueError as exc:
            raise ValueError("--viewport 格式应为 x,y,width,height 四个比例。") from exc
        box = (
            round(x * image.width),
            round(y * image.height),
            round((x + width) * image.width),
            round((y + height) * image.height),
        )
        image = image.crop(box)
    return image


def describe_plan(
    config: dict[str, Any], view: Image.Image, name: str | None = None
) -> str:
    """打印用的一段文字：画面状态、场上英雄 → 席位、4×7 网格、28 格计划。"""
    aspect = aspect_ratio(view.size)
    rounds = ws.read_round(view)
    state, _screen = ws.detect_state(view, rounds)
    lines = [
        f"画面：{'第' + str(rounds) + '回合 ' if rounds is not None else ''}{state}"
        f"（游戏画面 {view.width}×{view.height}）"
    ]
    points = ws.board_heroes(
        view, top_fraction=HERO_SCAN_TOP, bottom_fraction=HERO_SCAN_BOTTOM,
        bar_offset=HERO_BAR_OFFSET,
    )
    clusters = cluster_points(points, aspect)
    lines.append(f"场上英雄（按血条）：{len(clusters)} 个")
    for x, y, count in clusters:
        row, column, distance = nearest_cell(config, (x, y), aspect)
        extra = "" if count == 1 else f"，{count} 条血条"
        lines.append(
            f"  ({x:.3f},{y:.3f}) → 离第{row}行第{column}列最近"
            f"（距 {distance:.3f}{extra}）"
        )
    centres = cell_centers(config)
    lines.append(f"初步网格：{len(centres)} 行 × {len(centres[0])} 列")
    for row_index, row in enumerate(centres, start=1):
        lines.append(
            f"  第{row_index}行："
            + "  ".join(f"({x:.3f},{y:.3f})" for x, y in row)
        )
    lines.append("校准步骤：")
    lines.append("  1. 备战席已有英雄就直接用；没有才买一个（商店展开时）")
    lines.append("  2. 关闭商店（点右下能量按钮；不行就点棋盘空白）")
    lines.append("  3. 场上已有的英雄保留不卖，只用新上阵的这只逐格校准")
    if name:
        lines.append(f"  4. 把 {name} 拖到第1行第1列，截图验证")
    else:
        lines.append("  4. 把备战席上的英雄拖到第1行第1列，截图验证")
    rows, columns = len(centres), len(centres[0])
    order = calibration_cell_order(rows, columns)
    steps = []
    for number, (row_index, column_index) in enumerate(order, start=1):
        if number == 1:
            continue  # 第 1 步是“从备战席放到一排一列”，这里列的是之后的移动
        x, y = centres[row_index - 1][column_index - 1]
        steps.append(
            f"{number - 1}.第{row_index}行第{column_index}列 ({x:.3f},{y:.3f})"
        )
    lines.append("  5. 顺序：四个角 → 左右两侧 → 其余格子")
    lines.append(
        f"  6. 依次移动到（共 {len(order) - 1} 次移动）：" + "；".join(steps)
    )
    lines.append("演练结束：没有发出任何鼠标事件。")
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "战场席位校准：买一个英雄，逐格拖动并截图验证 4×7 全部席位。"
            "默认只演练（读画面、打印计划），加 --execute 才真正操作。"
        )
    )
    parser.add_argument(
        "--execute", action="store_true", help="真正发送鼠标事件（默认只演练）。"
    )
    parser.add_argument(
        "--screenshot",
        type=Path,
        help="用已有截图做离线检查（只读，不能配合 --execute）。",
    )
    parser.add_argument(
        "--viewport",
        help="截图中游戏画面的比例 x,y,width,height；省略时按整张截图计算。",
    )
    parser.add_argument(
        "--coordinates", type=Path, default=wa.COORDINATES, help="坐标配置文件。"
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=3,
        help="某一格没验证通过时最多再试几次（默认 3）。",
    )
    parser.add_argument(
        "--wait",
        type=float,
        default=180.0,
        help="等备战画面最多多少秒（默认 180）。",
    )
    parser.add_argument(
        "--no-write",
        action="store_true",
        help="全部验证通过也不改 config/coordinates.json，只写报告。",
    )
    parser.add_argument(
        "--cleanup", action="store_true", help="校准完成后把英雄卖掉。"
    )
    parser.add_argument(
        "--owner", default=wa.WINDOW_OWNER, help="模拟器窗口所有者名称。"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    command = " ".join(argv if argv is not None else sys.argv[1:])
    wa.start_output_log(
        f"启动 wanxiangqi_calibrate.py {command}"
        f"（{'执行' if args.execute else '演练'}）".replace("  ", " ")
    )
    try:
        if args.screenshot is not None and args.execute:
            raise RuntimeError("--screenshot 是离线截图，不能配合 --execute。")
        if args.screenshot is not None:
            config = wa.load_config(args.coordinates)
            view = load_offline_view(args.screenshot, args.viewport)
            print(describe_plan(config, view), flush=True)
            return 0
        if args.execute:
            wa._require_executable()
            wa._focus_window(args.owner, "activate", required=True)
        wa.set_action_context("校准")
        calibration = Calibration(
            execute=args.execute,
            coordinates=args.coordinates,
            retries=max(0, args.retries),
            wait_seconds=args.wait,
            write=not args.no_write,
            cleanup=args.cleanup,
            owners=args.owner,
        )
        if not args.execute:
            frame = calibration.wait_for_prep()
            print(describe_plan(calibration.config, frame.view), flush=True)
            return 0
        wa.record_command("—— 开始战场席位校准 ——")
        return calibration.run()
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    finally:
        wa.flush_pending_after_shot()


if __name__ == "__main__":
    sys.exit(main())
