#!/usr/bin/env python3
"""Annotate the bench (备战席) key regions in the 备战 screenshots.

Each screenshot in 主要画面截图/备战 is analysed for:

* the passive pane (被动：究极弩炮) at the left of the bench row,
* every bench tile, which may be a card or the gold weapon slot,
* the name-text band at the bottom of each tile,
* the quality/level badge in the top-left corner of each card tile,
* the card name itself.  Neighbouring cards cover most of the name, so the
  visible prefix is read with OCR, the full name length is measured from the
  centred text, and the result is matched against the card catalog.  Names
  that stay unreadable are matched by their card art against cards whose
  names were resolved elsewhere in the batch.

The script writes an annotated copy (plus a 2x crop of the bench row) and one
JSON file containing the pixel and normalized coordinates of every region.

Usage:
    python3 annotate_bench.py
    python3 annotate_bench.py --source 主要画面截图/备战 --output /tmp/bench
    python3 annotate_bench.py --no-names        # geometry only, no OCR
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import queue
import subprocess
import tempfile
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from typing import Any

from wanxiangqi_env import ensure_dependencies

ensure_dependencies()

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from wanxiangqi.paths import ROOT
DEFAULT_SOURCE = ROOT / "主要画面截图" / "备战"
DEFAULT_OUTPUT = DEFAULT_SOURCE / "标注"

FONT_CANDIDATES = (
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
)

COLORS = {
    "tile": (64, 220, 96),
    "name": (255, 198, 40),
    "badge": (255, 72, 72),
    "passive": (72, 156, 255),
}

# The badge sits at a fixed offset inside a tile; the pane keeps its height
# while the tiles get narrower, so these offsets are not scaled with pitch.
BADGE_OFFSET_X = 42
BADGE_OFFSET_Y = 46
PANE_BOTTOM_INSET = 6

# Live screenshots do not carry the card count in their file name, so the
# layout is inferred from the row: the last card is fully visible, its width
# follows the constant card aspect, and overlapping cards make the bench band
# repeat every pitch.
CARD_ASPECT = 1.10
PITCH_MIN = 80
PITCH_MAX = 430
PITCH_MIN_STRENGTH = 0.22
WEAPON_OVERSHOOT = 1.5

CATALOG_FILES = (
    ("英雄", "hero.json"),
    ("效果牌", "effect.json"),
    ("装备", "equipment.json"),
    ("天赋牌", "talent.json"),
)
VISION_SOURCE = ROOT / "tools" / "vision_ocr.swift"
VISION_BINARY = ROOT / ".cache" / "vision_ocr"

# Name crops: keep a black margin so the OCR engines see the clipped glyph as
# text rather than as the edge of the image.
NAME_PADDING = 15
NAME_SCALE = 4
NAME_HALF_HEIGHT = 26
# Advance of one name glyph, as a fraction of the card width (measured across
# the sample screenshots when the last card's name cannot be calibrated).
NAME_ADVANCE_RATIO = 0.103

# Card-art matching for names that the OCR cannot read at all.
ART_CANONICAL_WIDTH = 300.0
ART_MAX_DISTANCE = 0.16
ART_MIN_MARGIN = 1.8
ART_MIN_GAP = 0.15


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _runs(active: np.ndarray, min_width: int) -> list[tuple[int, int]]:
    """Return [start, end] index pairs of runs of True at least min_width long."""
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for index, value in enumerate(list(active) + [False]):
        if value and start is None:
            start = index
        elif not value and start is not None:
            if index - start >= min_width:
                runs.append((start, index - 1))
            start = None
    return runs


def _cluster(
    items: list[tuple], first: int, second: int, tolerance: int = 8
) -> list[list[tuple]]:
    """Group tuples whose two compared fields are close to each other."""
    clusters: list[list[tuple]] = []
    keys: list[tuple[int, int]] = []
    for item in items:
        matched = False
        for index, key in enumerate(keys):
            if (
                abs(key[0] - item[first]) <= tolerance
                and abs(key[1] - item[second]) <= tolerance
            ):
                clusters[index].append(item)
                matched = True
                break
        if not matched:
            keys.append((item[first], item[second]))
            clusters.append([item])
    return clusters


ROW_LEFT_FRACTION = 400 / 2940
ROW_RIGHT_FRACTION = 2700 / 2940

# The passive pane beside the bench row is ~330 px wide in the reference
# screenshots but ~250 px in a full-match window, so the window is generous;
# the pane+row pair still has to repeat across scan lines to win.
PANE_WIDTH_MIN = 200
PANE_WIDTH_MAX = 440


def row_limits(width: int) -> tuple[int, int]:
    """Horizontal window that holds the bench row, scaled to the image width.

    The bench only occupies the middle of the game content; the limits keep
    unrelated artwork edges (far left/right of the frame) out of the fit.  They
    are fractions so a cropped game viewport behaves like a full screenshot.
    """
    return round(width * ROW_LEFT_FRACTION), round(width * ROW_RIGHT_FRACTION)


def find_row_anchor(gray: np.ndarray) -> dict[str, Any] | None:
    """Locate the bench row top edge, the passive pane and the card row start.

    The pane and the first card tile start on the same horizontal edge, so the
    row is the first pair of wide edge runs separated by a small gap.  Runs are
    clustered over neighbouring scan lines to reject edges of card artwork.
    """
    height, width = gray.shape
    gradient = np.abs(np.diff(gray, axis=0)).astype(np.float32)
    pairs: list[tuple] = []
    singles: list[tuple] = []
    left_limit, right_limit = row_limits(width)

    for y in range(int(height * 0.66), int(height * 0.83)):
        band = gradient[max(0, y - 2) : y + 10].max(axis=0)
        band = np.convolve(band, np.ones(5, dtype=np.float32) / 5, mode="same")
        runs = [r for r in _runs(band > 8, 240) if left_limit <= r[0] <= right_limit]
        for first, second in zip(runs, runs[1:]):
            gap = second[0] - first[1]
            pane_width = first[1] - first[0]
            if (
                0 <= gap <= 120
                and PANE_WIDTH_MIN <= pane_width <= PANE_WIDTH_MAX
                and second[1] - second[0] >= 300
            ):
                pairs.append((y, first[0], first[1], second[0], second[1]))
        for run in runs:
            if PANE_WIDTH_MIN <= run[1] - run[0] <= PANE_WIDTH_MAX:
                singles.append((y, run[0], run[1]))

    if pairs:
        clusters = _cluster(pairs, 1, 3)
        clusters.sort(key=lambda c: (len(c), max(item[4] - item[3] for item in c)), reverse=True)
        best = clusters[0]
        top = int(np.median([item[0] for item in best]))
        pane_left = int(np.median([item[1] for item in best]))
        pane_right = int(np.median([item[2] for item in best]))
        row_start = int(np.median([item[3] for item in best]))
        return {
            "top": top,
            "pane": (pane_left, pane_right),
            "row_start": row_start,
            "has_row": True,
        }

    if singles:
        clusters = _cluster(singles, 1, 2)
        clusters.sort(key=len, reverse=True)
        best = clusters[0]
        return {
            "top": int(np.median([item[0] for item in best])),
            "pane": (
                int(np.median([item[1] for item in best])),
                int(np.median([item[2] for item in best])),
            ),
            "row_start": None,
            "has_row": False,
        }
    return None


def refine_top(gray: np.ndarray, anchor: dict[str, Any]) -> int:
    """Pick the strongest horizontal edge within a few pixels of the estimate."""
    top_est = anchor["top"]
    pane_left, pane_right = anchor["pane"]
    left, right = pane_left + 10, pane_right - 10
    gradient = np.abs(np.diff(gray, axis=0)).astype(np.float32)
    low = max(1, top_est - 10)
    high = min(gray.shape[0] - 2, top_est + 10)
    scores = gradient[low:high, left:right].mean(axis=1)
    return low + int(scores.argmax())


def row_runs(
    gray: np.ndarray, top: int, row_start: int, pane: tuple[int, int] | None = None
) -> tuple[int, int]:
    """Return the start/end of the card-row top edge at the refined top line.

    The card row begins at the passive pane's right edge.  The leftmost wide
    run on the line is normally the pane itself, so runs inside the pane are
    skipped; when the pane's top edge is too faint to register (a full-match
    window) the first run is already the card row.  The anchor's ``row_start``
    is only a fallback for lines where no run can be read at all.
    """
    gradient = np.abs(np.diff(gray, axis=0)).astype(np.float32)
    band = gradient[max(0, top - 2) : top + 10].max(axis=0)
    band = np.convolve(band, np.ones(5, dtype=np.float32) / 5, mode="same")
    left_limit, right_limit = row_limits(gray.shape[1])
    runs = [r for r in _runs(band > 8, 200) if left_limit <= r[0] <= right_limit]
    if not runs:
        return row_start, row_start
    start = runs[0][0]
    if pane is not None:
        after_pane = [r for r in runs if r[0] >= pane[1] - 8]
        if after_pane:
            start = after_pane[0][0]
    ends = [r[1] for r in runs if start - 12 <= r[0] <= start + 1600]
    return start, (max(ends) if ends else start)


def _column_score(gray: np.ndarray, top: int) -> np.ndarray:
    """Strength of a vertical border at every x inside the bench band."""
    band = gray[top + 15 : top + 250].astype(np.float32)
    gradient = np.abs(np.diff(band, axis=1))
    score = (gradient > 15).mean(axis=0) + 0.4 * (gradient > 30).mean(axis=0)
    return np.convolve(score, np.ones(3, dtype=np.float32) / 3, mode="same")


def column_peaks(gray: np.ndarray, top: int) -> list[tuple[int, float]]:
    """Vertical card borders as peaks of the column edge score."""
    score = _column_score(gray, top)
    peaks: list[tuple[int, float]] = []
    for x in range(3, len(score) - 3):
        if score[x] == score[x - 3 : x + 4].max() and score[x] > 0.45:
            peaks.append((x, float(score[x])))
    return peaks


def fit_pitch(peaks: list[tuple[int, float]], b0: int, tile_count: int) -> float:
    """Fit the tile pitch so that tile borders land on strong column edges."""
    best_score = -1.0
    best_pitch = 300.0
    for pitch_tenths in range(900, 4201, 2):
        pitch = pitch_tenths / 10
        if b0 + pitch * tile_count > 2800:
            continue
        total = 0.0
        hits = 0
        for index in range(tile_count + 1):
            x = b0 + index * pitch
            near = [value for px, value in peaks if abs(px - x) <= 6]
            if near:
                total += max(near)
                hits += 1
        score = total + 0.25 * hits
        if score > best_score:
            best_score, best_pitch = score, pitch

    # Refine using the peaks that matched the coarse grid.
    matched: list[tuple[int, int]] = []
    for index in range(tile_count + 1):
        x = b0 + index * best_pitch
        near = [(abs(px - x), px) for px, _ in peaks if abs(px - x) <= 4]
        if near:
            matched.append((index, min(near)[1]))
    if len(matched) >= 2:
        numerator = sum(index * (x - b0) for index, x in matched)
        denominator = sum(index * index for index, _ in matched)
        if denominator:
            refined = numerator / denominator
            if 90 <= refined <= 420:
                best_pitch = refined
    return best_pitch


def _dominant_pitch(
    gray: np.ndarray, top: int, left: int, right: int
) -> tuple[float | None, float]:
    """Card pitch from the autocorrelation of the vertical-border strength.

    Overlapping cards repeat the same card layout every pitch, which shows up
    as an autocorrelation peak.  A single card has nothing to repeat, so the
    caller falls back to the card width.  Returns ``(pitch, strength)`` with
    ``strength`` normalised to the zero-lag correlation.
    """
    score = _column_score(gray, top)
    low, high = max(0, left - 10), min(len(score), right + 10)
    window = score[low:high].astype(np.float64)
    if len(window) < 2 * PITCH_MIN:
        return None, 0.0
    window -= window.mean()
    if not np.any(window):
        return None, 0.0
    correlation = np.correlate(window, window, mode="full")[len(window) - 1 :]
    correlation /= correlation[0]
    best_lag, best_value = None, -1.0
    for lag in range(PITCH_MIN, min(PITCH_MAX, len(correlation) - 2) + 1):
        local = correlation[max(0, lag - 3) : lag + 4]
        if correlation[lag] >= local.max() and correlation[lag] > best_value:
            best_lag, best_value = lag, float(correlation[lag])
    return (float(best_lag), best_value) if best_lag is not None else (None, 0.0)


def _infer_card_count(
    gray: np.ndarray, hsv: np.ndarray, top: int, row_start: int, row_end: int
) -> dict[str, Any]:
    """Guess the bench card count (and weapon slot) of a live screenshot."""
    name_row = find_name_row(hsv, row_start, row_end, top)
    card_bottom = find_card_bottom(gray, row_start + 6, row_end - 6, name_row)
    card_height = card_bottom - top
    pitch, strength = _dominant_pitch(gray, top, row_start, row_end)
    # 2026-11-30 修 bug（用户“战斗阶段卡牌变小误识别”）：卡牌宽度优先用实测
    # pitch（紧密排列的卡牌 pitch≈卡宽），而不是固定 CARD_ASPECT=1.10（备战
    # 大卡比例）从卡高推。战斗小卡宽高比 0.77，用 1.10 推会高估 43%（223 vs
    # 157px），导致卡数算错 → fit_pitch 切牌边界错位 → 卡牌误识别。
    if pitch is not None and strength >= PITCH_MIN_STRENGTH:
        card_width = float(pitch)  # 实测间距≈卡宽，比 aspect 推算准
    else:
        # 检测不到 pitch 时才退回 aspect 推算（兼頙备战大卡，保留原逻辑）。
        card_width = CARD_ASPECT * card_height
        pitch = card_width
    tiles = max(1, round((row_end - row_start - card_width) / pitch) + 1)
    # A weapon slot in front of the cards lengthens the row by one pitch, but
    # so does a card whose full width exceeds the pitch; the slot is the only
    # tile without a quality badge, which resolves the ambiguity.
    extra = row_end - (row_start + tiles * pitch)
    has_weapon = tiles > 1 and extra > 0.5 * pitch and detect_badge(hsv, row_start, top) is None
    return {
        "card_count": tiles - (1 if has_weapon else 0),
        "has_weapon_slot": has_weapon,
        "pitch": round(float(pitch), 2),
        "pitch_strength": round(strength, 3),
        "card_width": round(card_width, 1),
    }


def detect_badge(
    hsv: np.ndarray, tile_left: float, top: int
) -> tuple[int, int, int, int] | None:
    """Find the quality/level badge in the top-left corner of one tile.

    The badge is a white four-point star (or three dots on 终极 cards) inside a
    coloured disc, always at a fixed offset from the tile corner.  Searching a
    small window at that offset keeps card artwork from registering as badges.
    """
    left = int(max(0, tile_left))
    right = int(min(hsv.shape[1], tile_left + 72))
    window_top, window_bottom = top + 22, top + 72
    if right - left < 20:
        return None
    sub = hsv[window_top:window_bottom, left:right]
    mask = ((sub[..., 2] > 185) & (sub[..., 1] < 70)).astype(np.uint8)
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)

    expected_x = tile_left + BADGE_OFFSET_X
    expected_y = top + BADGE_OFFSET_Y
    boxes: list[list[int]] = []
    for index in range(1, count):
        x, y, width, height, area = stats[index]
        if area < 25 or width < 6 or height < 6 or width > 38 or height > 38:
            continue
        center_x = left + x + width / 2
        center_y = window_top + y + height / 2
        # Keep only blobs belonging to the badge, not to the card artwork.
        if abs(center_x - expected_x) > 20 or abs(center_y - expected_y) > 14:
            continue
        boxes.append([x, y, x + width, y + height])

    # Merge the three dots of a 终极 badge into one region.
    changed = True
    while changed:
        changed = False
        merged: list[list[int]] = []
        while boxes:
            box = boxes.pop()
            for other in merged:
                if (
                    box[0] <= other[2] + 12
                    and box[2] >= other[0] - 12
                    and box[1] <= other[3] + 12
                    and box[3] >= other[1] - 12
                ):
                    other[0] = min(other[0], box[0])
                    other[1] = min(other[1], box[1])
                    other[2] = max(other[2], box[2])
                    other[3] = max(other[3], box[3])
                    changed = True
                    break
            else:
                merged.append(box)
        boxes = merged

    best: tuple[float, list[int]] | None = None
    for x0, y0, x1, y1 in boxes:
        width, height = x1 - x0, y1 - y0
        if not (10 <= width <= 44 and 10 <= height <= 44):
            continue
        center_x = left + (x0 + x1) / 2
        center_y = window_top + (y0 + y1) / 2
        if abs(center_x - expected_x) > 16 or abs(center_y - expected_y) > 11:
            continue
        distance = abs(center_x - expected_x) + abs(center_y - expected_y)
        if best is None or distance < best[0]:
            best = (distance, [left + x0, window_top + y0, left + x1, window_top + y1])
    return tuple(best[1]) if best else None


def find_name_row(hsv: np.ndarray, left: int, right: int, top: int) -> int:
    """Locate the card-name text row from the histogram of glyph centres."""
    y0 = top + 150
    y1 = min(top + 320, hsv.shape[0] - 1)
    mask = ((hsv[y0:y1, left:right, 2] > 175) & (hsv[y0:y1, left:right, 1] < 80)).astype(
        np.uint8
    )
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    centres: list[float] = []
    for index in range(1, count):
        _, y, width, height, area = stats[index]
        if not (10 <= height <= 50 and 6 <= width <= 60 and area >= 30):
            continue
        if not (0.25 <= width / height <= 3.5):
            continue
        centres.append(y + height / 2)
    if not centres:
        return top + 265
    histogram = np.bincount(
        np.round(centres).astype(int), minlength=y1 - y0
    ).astype(np.float32)
    histogram = np.convolve(histogram, np.ones(15, dtype=np.float32) / 15, mode="same")
    return y0 + int(histogram.argmax())


def find_card_bottom(gray: np.ndarray, left: int, right: int, name_row: int) -> int:
    """Card bottom border: strongest row edge just below the name text."""
    gradient = np.abs(np.diff(gray[:, left:right], axis=0)).astype(np.float32)
    profile = gradient.mean(axis=1)
    low = name_row + 18
    high = min(name_row + 52, len(profile) - 1)
    if high <= low:
        return name_row + 33
    return low + int(profile[low:high].argmax())


def find_window_bottom(gray: np.ndarray, top: int) -> int:
    """Bottom edge of the game window, used as the passive-pane bottom."""
    gradient = np.abs(np.diff(gray, axis=0)).astype(np.float32)
    profile = gradient.mean(axis=1)
    low = top + 200
    high = min(int(gray.shape[0] * 0.95), len(profile) - 1)
    if high <= low:
        return top + 334
    return low + int(profile[low:high].argmax())


def _rect(x0: float, y0: float, x1: float, y1: float) -> list[int]:
    return [int(round(x0)), int(round(y0)), int(round(x1 - x0)), int(round(y1 - y0))]


def _normalized(rect: list[int], size: tuple[int, int]) -> list[float]:
    width, height = size
    return [
        round(rect[0] / width, 6),
        round(rect[1] / height, 6),
        round(rect[2] / width, 6),
        round(rect[3] / height, 6),
    ]


def analyse(path: Path) -> dict[str, Any]:
    """Detect all bench regions in one batch screenshot (named after its count)."""
    return analyse_image(
        Image.open(path).convert("RGB"), expected_cards=int(path.stem), source=path.name
    )


def analyse_image(
    image: Image.Image,
    expected_cards: int | None = None,
    source: str = "",
) -> dict[str, Any]:
    """Detect all bench regions in one screenshot.

    ``expected_cards`` fixes the layout when the card count is known; ``None``
    infers it from the row, which is what live screenshots need.
    """
    image = image.convert("RGB")
    rgb = np.asarray(image)
    gray = np.asarray(image.convert("L"), dtype=np.int16)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    width, height = image.size

    anchor = find_row_anchor(gray)
    if anchor is None:
        raise RuntimeError("未找到备战席" + (f": {source}" if source else ""))
    top = refine_top(gray, anchor)
    pane_left, pane_right = anchor["pane"]
    window_bottom = find_window_bottom(gray, top)
    pane_rect = _rect(
        pane_left, top, pane_right, min(window_bottom - PANE_BOTTOM_INSET, top + 340)
    )

    inference: dict[str, Any] | None = None
    _, right_limit = row_limits(width)
    if expected_cards is None and anchor["has_row"]:
        row_start, row_end_hint = row_runs(gray, top, anchor["row_start"], anchor["pane"])
        edges = column_peaks(gray, top)
        pre_end = max(
            [row_end_hint]
            + [px for px, value in edges if value >= 0.55 and row_start <= px <= right_limit]
        )
        inference = _infer_card_count(gray, hsv, top, row_start, int(pre_end))
        expected_cards = int(inference["card_count"])

    result: dict[str, Any] = {
        "source": source,
        "image_size": [width, height],
        "card_count": expected_cards if expected_cards is not None else 0,
        "bench_row": None,
        "passive_pane": {
            "label": "究极弩炮",
            "pixel_xywh": pane_rect,
            "normalized_xywh": _normalized(pane_rect, (width, height)),
        },
        "tiles": [],
    }
    if inference is not None:
        result["inference"] = inference
    if not anchor["has_row"] or not expected_cards:
        return result

    row_start, row_end_hint = row_runs(gray, top, anchor["row_start"], anchor["pane"])
    b0 = row_start
    peaks = column_peaks(gray, top)
    pitch = fit_pitch(peaks, b0, expected_cards)

    # The row ends at the right border of the last (fully visible) card.  That
    # border is the rightmost strong column edge in the bench band; the top
    # edge run can stop early when the last card's art is bright.
    strong_edges = [
        px
        for px, value in peaks
        if value >= 0.55 and b0 + 0.5 * pitch <= px <= right_limit
    ]
    row_end = max([row_end_hint, b0 + 0.6 * pitch] + strong_edges)
    row_end = int(min(row_end, width - 1))

    # The weapon slot only appears when the row is overfull: it adds one tile
    # in front of the cards, and the row therefore reaches more than one extra
    # pitch past the last card's grid line.
    overshoot = row_end - (b0 + expected_cards * pitch)
    has_weapon = overshoot > WEAPON_OVERSHOOT * pitch
    tile_count = expected_cards + (1 if has_weapon else 0)

    badges = [detect_badge(hsv, b0 + index * pitch, top) for index in range(tile_count)]

    grid_edges = [b0 + index * pitch for index in range(tile_count + 1)]
    name_row = find_name_row(hsv, int(b0), int(row_end), top)
    card_bottom = find_card_bottom(gray, int(b0) + 6, int(row_end) - 6, name_row)

    tiles: list[dict[str, Any]] = []
    for index in range(tile_count):
        left = grid_edges[index]
        right = row_end if index == tile_count - 1 else grid_edges[index + 1]
        is_weapon = has_weapon and index == 0
        badge = None if is_weapon else badges[index]
        slot = _rect(left, top, right, card_bottom)
        name_band = _rect(left, name_row - 22, right, name_row + 22)
        badge_rect = None
        if badge is not None:
            center_x = (badge[0] + badge[2]) / 2
            center_y = (badge[1] + badge[3]) / 2
            badge_rect = _rect(center_x - 23, center_y - 23, center_x + 23, center_y + 23)
        tiles.append(
            {
                "index": index,
                "role": "weapon" if is_weapon else "card",
                "label": "武器" if is_weapon else f"卡{index - (1 if has_weapon else 0) + 1}",
                "slot": {
                    "pixel_xywh": slot,
                    "normalized_xywh": _normalized(slot, (width, height)),
                },
                "name_band": {
                    "pixel_xywh": name_band,
                    "normalized_xywh": _normalized(name_band, (width, height)),
                },
                "quality_badge": None
                if badge_rect is None
                else {
                    "pixel_xywh": badge_rect,
                    "normalized_xywh": _normalized(badge_rect, (width, height)),
                },
            }
        )

    result["bench_row"] = {
        "top": int(top),
        "card_bottom": int(card_bottom),
        "name_row": int(name_row),
        "pitch": round(float(pitch), 2),
        "tile_count": tile_count,
        "has_weapon_slot": has_weapon,
        "row_start": int(round(b0)),
        "row_end": int(row_end),
    }
    result["tiles"] = tiles
    return result


# ---------------------------------------------------------------------------
# Card names
#
# Every card but the last one is partly covered by its right neighbour, so the
# name text is clipped.  The visible part is still enough to resolve the name:
# the glyphs are centred on the full card, which makes the text width (and thus
# the character count) measurable from the first glyph's left edge, and the
# visible prefix selects the matching catalog entry.  When fewer than one
# character is visible the card art identifies the card against cards whose
# names were resolved elsewhere in the batch.
# ---------------------------------------------------------------------------


def load_catalog_items() -> list[dict[str, Any]]:
    """Every card name from data/*.json, tagged with its category."""
    items: list[dict[str, Any]] = []
    for category, filename in CATALOG_FILES:
        path = ROOT / "data" / filename
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for entry in payload.get("items", []):
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name", "")).strip()
            if name:
                items.append(
                    {"category": category, "name": name, "quality": entry.get("quality")}
                )
    return items


def _vision_helper() -> Path | None:
    """Build the Vision OCR helper on first use; None when unavailable."""
    if not VISION_SOURCE.exists():
        return None
    try:
        stale = (
            not VISION_BINARY.exists()
            or VISION_BINARY.stat().st_mtime < VISION_SOURCE.stat().st_mtime
        )
        if stale:
            VISION_BINARY.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["swiftc", "-O", str(VISION_SOURCE), "-o", str(VISION_BINARY)],
                check=True,
                capture_output=True,
                timeout=300,
            )
    except (OSError, subprocess.SubprocessError):
        return None
    return VISION_BINARY if VISION_BINARY.exists() else None


def _visible_text(raw: str) -> str:
    return "".join(char for char in raw if "一" <= char <= "鿿")


def _tesseract_text(crop: Image.Image) -> list[str]:
    """Fallback OCR for when the Vision helper is unavailable.

    Only used when Vision cannot run at all: its readings are far better, and
    on a blank crop Tesseract tends to invent a stray glyph ("一一一一",
    "入下泛"), which the callers would then treat as real text.
    """
    texts: list[str] = []
    buffer = BytesIO()
    crop.save(buffer, format="PNG")
    data = buffer.getvalue()
    for psm in (7, 6):
        try:
            process = subprocess.run(
                ["tesseract", "stdin", "stdout", "-l", "chi_sim", "--psm", str(psm)],
                input=data,
                capture_output=True,
                timeout=30,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        text = _visible_text(process.stdout.decode("utf-8", "replace"))
        if text and text not in texts:
            texts.append(text)
        if texts:
            # psm 7 already read the line; don't pay for a second pass.
            break
    return texts


# OCR is the slowest part of a frame (the screenshot loop runs every ~1.5 s).
# Two things make it much cheaper:
#
# * one long-running ``vision_ocr --serve`` process instead of one spawn per
#   call (start-up and Vision warm-up cost ~0.15 s, the crop itself ~0.03 s);
# * a small cache keyed by the crop's pixels, so a band that has not changed
#   since the last read (the bench while idle, the round title) is free.
_OCR_LOCK = threading.Lock()
_OCR_CACHE: "OrderedDict[tuple, list[tuple[str, float, float]]]" = OrderedDict()
_OCR_CACHE_MAX = 64
_OCR_CACHE_GENERATION = 0
_OCR_CONTEXT = threading.local()


@contextmanager
def independent_scene_ocr():
    """Use a bounded separate OCR invocation; never queue behind live actions."""
    old = getattr(_OCR_CONTEXT, "independent", False)
    _OCR_CONTEXT.independent = True
    try:
        yield
    finally:
        _OCR_CONTEXT.independent = old


class _VisionServer:
    """A long-running ``vision_ocr --serve`` helper.

    The helper reads one tab-separated path list per stdin line and answers
    with ``<stem>\\t<readings>`` lines followed by ``__end__``.  A reader
    thread drains stdout into a queue, so a stuck helper can be timed out
    instead of blocking the bot forever.
    """

    def __init__(self, helper: Path) -> None:
        self.lock = threading.Lock()
        self.process = subprocess.Popen(
            [str(helper), "--serve"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self.lines: "queue.Queue[str | None]" = queue.Queue()
        threading.Thread(target=self._drain, daemon=True).start()

    def _drain(self) -> None:
        assert self.process.stdout is not None
        for line in self.process.stdout:
            self.lines.put(line.rstrip("\n"))
        self.lines.put(None)

    def request(self, paths: list[Path], timeout: float = 10.0) -> dict[str, str]:
        assert self.process.stdin is not None
        self.process.stdin.write("\t".join(str(path) for path in paths) + "\n")
        self.process.stdin.flush()
        readings: dict[str, str] = {}
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("vision helper timed out")
            try:
                line = self.lines.get(timeout=remaining)
            except queue.Empty as exc:
                raise TimeoutError("vision helper timed out") from exc
            if line is None:
                raise OSError("vision helper exited")
            if line == "__end__":
                return readings
            stem, _, text = line.partition("\t")
            readings[stem] = text

    def close(self) -> None:
        # 不要先关 stdin：助手卡在长 OCR 请求时管道可能写满，
        # stdin.close() 会一直阻塞（实机新局清理曾因此卡 4 分钟）。
        # 清理阶段直接 kill，再短暂等它退出。
        try:
            self.process.kill()
        except OSError:
            pass
        try:
            self.process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            pass


# 常驻助手池（2026-11-29 时延分析）：一次多裁剪的 OCR（备战席三段窗、
# 局外按钮）拆给多个助手**并行**读，等的时间从“每张一轮来回”变成
# “最慢的那张”。单张裁剪的请求不受影响。
_VISION_POOL: "list[_VisionServer]" = []
_VISION_POOL_SIZE = 2
_VISION_POOL_INDEX = 0
_VISION_POOL_LOCK = threading.Lock()
_VISION_SERVER_FAILED = False


def _drop_vision_server(server: _VisionServer) -> None:
    with _VISION_POOL_LOCK:
        if server in _VISION_POOL:
            _VISION_POOL.remove(server)
    server.close()


def stop_vision_server() -> None:
    """Shut the persistent helpers down (tests, or before rebuilding them)."""
    global _VISION_SERVER_FAILED
    with _VISION_POOL_LOCK:
        servers = list(_VISION_POOL)
        _VISION_POOL.clear()
    for server in servers:
        server.close()
    _VISION_SERVER_FAILED = False


def clear_caches() -> None:
    """对局结束清理：丢掉 OCR 结果缓存，并让常驻的 Vision 助手退场。

    助手进程（``vision_ocr --serve``）跟着机器人跑一整夜时，Vision 内部的
    缓存只涨不落；每局结束让它退场，下一局第一次 OCR 会重新启动一个。
    结果缓存本来只有 64 条，一起清掉，免得上一局的读数带进下一局。
    """
    global _OCR_CACHE_GENERATION
    with _OCR_LOCK:
        _OCR_CACHE.clear()
        _OCR_CACHE_GENERATION += 1
    stop_vision_server()


def _vision_servers(want: int) -> list[_VisionServer]:
    """取最多 want 个能用的助手（池没满就补起）。"""
    global _VISION_SERVER_FAILED
    with _VISION_POOL_LOCK:
        _VISION_POOL[:] = [
            server for server in _VISION_POOL if server.process.poll() is None
        ]
        while len(_VISION_POOL) < want and not _VISION_SERVER_FAILED:
            helper = _vision_helper()
            if helper is None:
                break
            try:
                _VISION_POOL.append(_VisionServer(helper))
            except OSError:
                _VISION_SERVER_FAILED = True
                break
        return list(_VISION_POOL[:want])


def _vision_readings(paths: list[Path]) -> dict[str, str] | None:
    """Read every image in helper call(s); None when Vision is unavailable.

    多张裁剪拆给池里的多个助手并行读（每个助手一段，谁慢等谁）。
    """
    if not paths:
        return {}
    if getattr(_OCR_CONTEXT, "independent", False):
        # Never compile or reset a shared helper from the scene worker.
        helper = VISION_BINARY if VISION_BINARY.is_file() else None
        return _vision_once(helper, paths, timeout=1.5)
    servers = _vision_servers(min(max(1, len(paths)), _VISION_POOL_SIZE))
    if servers:
        results: dict[str, str] = {}
        results_lock = threading.Lock()
        errors: list[Exception] = []

        def read_chunk(server: _VisionServer, chunk: list[Path]) -> None:
            try:
                with server.lock:
                    part = server.request(chunk)
                with results_lock:
                    results.update(part)
            except (OSError, ValueError, TimeoutError) as exc:
                errors.append(exc)
                _drop_vision_server(server)

        threads = [
            threading.Thread(target=read_chunk, args=(server, paths[index::len(servers)]))
            for index, server in enumerate(servers)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        if not errors:
            return results
    # The persistent helper is gone: try a one-shot run before giving up.
    return _vision_once(_vision_helper(), paths, timeout=300)


def _vision_once(helper: Path | None, paths: list[Path], *, timeout: float) -> dict[str, str] | None:
    if helper is None:
        return None
    try:
        process = subprocess.run(
            [str(helper), *[str(path) for path in paths]],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    readings: dict[str, str] = {}
    for line in process.stdout.splitlines():
        stem, _, text = line.partition("\t")
        readings[stem] = text
    return readings


def _crop_key(
    crop: Image.Image, cjk_only: bool, dedupe: bool
) -> tuple[Any, ...]:
    digest = hashlib.blake2b(crop.tobytes(), digest_size=16).digest()
    return (crop.size, digest, cjk_only, dedupe)


def _cache_get(key: tuple[Any, ...]) -> list[tuple[str, float, float]] | None:
    with _OCR_LOCK:
        found = _OCR_CACHE.get(key)
        if found is None:
            return None
        _OCR_CACHE.move_to_end(key)
        return found


def _cache_put(key: tuple[Any, ...], readings: list[tuple[str, float, float]], *, generation=None) -> None:
    with _OCR_LOCK:
        if generation is not None and generation != _OCR_CACHE_GENERATION:
            return  # An OCR request started in a previous match.
        _OCR_CACHE[key] = readings
        _OCR_CACHE.move_to_end(key)
        while len(_OCR_CACHE) > _OCR_CACHE_MAX:
            _OCR_CACHE.popitem(last=False)


def read_visible_texts(
    crops: dict[str, Image.Image], *, cjk_only: bool = True, dedupe: bool = True
) -> dict[str, list[tuple[str, float, float]]]:
    """Candidate readings of the visible name part, keyed by ``stem:label``.

    Each reading is ``(text, left_edge, box_width)``, both edges as fractions
    of the crop width; they are 0.0 when the engine reports no position.

    ``cjk_only`` keeps just the ideographs (the bench names); pass False to
    keep digits and Latin text too, e.g. for shop-style titles such as
    ``3阶英雄兑换券``.  ``dedupe`` drops repeated readings of one text; turn it
    off when the same name can appear on several cards (a selection dialog
    may offer two copies of one hero).
    """
    from wanxiangqi_lineups import ali_mode
    if ali_mode:
        return {key: [] for key in crops}
    results: dict[str, list[tuple[str, float, float]]] = {}
    missing: dict[str, Image.Image] = {}
    keys: dict[str, tuple[Any, ...]] = {}
    for key, crop in crops.items():
        keys[key] = _crop_key(crop, cjk_only, dedupe)
        cached = _cache_get(keys[key])
        if cached is not None:
            results[key] = list(cached)
        else:
            missing[key] = crop
    if missing:
        with _OCR_LOCK:
            generation = _OCR_CACHE_GENERATION
        results.update(_read_crops(missing, cjk_only=cjk_only, dedupe=dedupe))
        for key in missing:
            # Do not cache background timeouts/empty results for live recognition.
            if results[key] or not getattr(_OCR_CONTEXT, "independent", False):
                _cache_put(keys[key], list(results[key]), generation=generation)
    return {key: results[key] for key in crops}


def _read_crops(
    crops: dict[str, Image.Image], *, cjk_only: bool, dedupe: bool
) -> dict[str, list[tuple[str, float, float]]]:
    results: dict[str, list[tuple[str, float, float]]] = {key: [] for key in crops}
    readings: dict[str, str] | None = None
    if crops:
        with tempfile.TemporaryDirectory(prefix="wanxiangqi-names-") as directory:
            files: dict[str, Path] = {}
            for index, (key, crop) in enumerate(crops.items()):
                path = Path(directory) / f"{index}.png"
                crop.save(path)
                files[key] = path
            readings = _vision_readings(list(files.values()))
        if readings is not None:
            for key, path in files.items():
                found: list[tuple[str, float, float]] = []
                for raw in readings.get(path.stem, "").split("|"):
                    head, _, tail = raw.rpartition("@")
                    left = width = 0.0
                    if head:
                        try:
                            left, width = (float(value) for value in tail.split(","))
                        except ValueError:
                            head = raw
                    text = _visible_text(head) if cjk_only else head.strip()
                    if not text:
                        continue
                    if not dedupe or not any(
                        existing == text for existing, _, _ in found
                    ):
                        found.append((text, left, width))
                results[key] = found
    if readings is None and not getattr(_OCR_CONTEXT, "independent", False):
        # The foreground can fall back to Tesseract; the heartbeat skips this tick.
        for key, found in results.items():
            if not found:
                results[key] = [(text, 0.0, 0.0) for text in _tesseract_text(crops[key])]
    return results


def name_crop(image: Image.Image, tile: dict[str, Any], name_row: int) -> Image.Image:
    x, _, width, _ = tile["slot"]["pixel_xywh"]
    band = image.crop(
        (x, name_row - NAME_HALF_HEIGHT, x + width, name_row + NAME_HALF_HEIGHT)
    )
    padded = Image.new(
        "RGB", (band.width + 2 * NAME_PADDING, band.height + 2 * NAME_PADDING), (0, 0, 0)
    )
    padded.paste(band, (NAME_PADDING, NAME_PADDING))
    return padded.resize(
        (padded.width * NAME_SCALE, padded.height * NAME_SCALE), Image.LANCZOS
    )


def _glyph_boxes(mask: np.ndarray) -> list[tuple[int, int, int, int]]:
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    boxes: list[tuple[int, int, int, int]] = []
    for index in range(1, count):
        x, y, width, height, area = stats[index]
        if not (18 <= height <= 44 and 7 <= width <= 52 and area >= 90):
            continue
        if area / float(width * height) < 0.22 or y > 32:
            continue
        boxes.append((int(x), int(y), int(width), int(height)))
    return sorted(boxes)


def _name_masks(rgb: np.ndarray) -> list[np.ndarray]:
    """Masks that isolate the light name glyphs from the card illustration."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))
    tophat = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel)
    return [
        ((hsv[:, :, 2] >= 175) & (hsv[:, :, 1] <= 90)).astype(np.uint8),
        ((hsv[:, :, 2] >= 150) & (hsv[:, :, 1] <= 130)).astype(np.uint8),
        (tophat >= 45).astype(np.uint8),
        (tophat >= 30).astype(np.uint8),
    ]


def name_text_start(
    rgb: np.ndarray, left: int, right: int, name_row: int, card_width: float
) -> int | None:
    """Left offset of the name glyphs inside the visible part of a card.

    The name is centred on the full card, so ``(card_width - 2 * offset)`` is
    the rendered width of the whole name even when its right part is covered.
    """
    band = rgb[name_row - 24 : name_row + 24, left:right]
    width = band.shape[1]
    if width < 20:
        return None
    best: tuple[tuple, int] | None = None
    for mask in _name_masks(band):
        chains: list[list[tuple[int, int, int, int]]] = []
        for box in _glyph_boxes(mask):
            if chains and box[0] - (chains[-1][-1][0] + chains[-1][-1][2]) <= 8:
                chains[-1].append(box)
            else:
                chains.append([box])
        for chain in chains:
            x0 = chain[0][0]
            x1 = chain[-1][0] + chain[-1][2]
            if x1 >= width - 4:
                # Clipped by the next card: the chain must start where a
                # centred name would start.
                plausible = 24 <= x0 <= card_width * 0.55
                score = (plausible, len(chain), -abs(x0 - card_width * 0.25))
            else:
                # Fully visible (the last card, or a short name): centred.
                # The tolerance allows for a glyph whose components the masks
                # split off, which would shift the measured centre a little.
                centre = (x0 + x1) / 2
                plausible = abs(centre - card_width / 2) <= 40
                score = (plausible, len(chain), -abs(centre - card_width / 2))
            if best is None or score > best[0]:
                best = (score, x0)
    if best is None or not best[0][0]:
        return None
    return best[1]


def _full_card_name(text: str, items: list[dict[str, Any]]) -> str | None:
    """The catalog name a fully visible name text matches (one misread allowed)."""
    best: tuple[int, str] | None = None
    for item in items:
        name = item["name"]
        if len(name) != len(text):
            continue
        matches = sum(1 for a, b in zip(text, name) if a == b)
        if matches < len(text) - 1:
            continue
        if best is None or matches > best[0]:
            best = (matches, name)
    return None if best is None else best[1]


def _name_matches(
    texts: list[str], est_len: float | None, items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Catalog names ranked by how well they explain the visible text."""
    best: dict[str, tuple[float, dict[str, Any]]] = {}
    for text in texts:
        if not text:
            continue
        for item in items:
            name = item["name"]
            if len(name) < len(text) - 1:
                continue
            if est_len is not None and abs(len(name) - est_len) > 0.9:
                continue
            size = min(len(text), len(name))
            exact = sum(1 for a, b in zip(text[:size], name[:size]) if a == b)
            prefix = exact / size
            tail = 1.0
            if size >= 2:
                tail = (
                    sum(1 for a, b in zip(text[: size - 1], name[: size - 1]) if a == b)
                    / (size - 1)
                )
            length_fit = (
                1.0
                if est_len is None
                else max(0.0, 1.0 - abs(len(name) - est_len) / 1.5)
            )
            score = (
                0.45 * prefix
                + 0.2 * tail
                + 0.2 * length_fit
                + 0.15 * min(1.0, len(text) / len(name))
            )
            current = best.get(name)
            if current is None or score > current[0]:
                best[name] = (score, item)
    ranked = [dict(item, score=round(score, 3)) for score, item in best.values()]
    ranked.sort(key=lambda entry: entry["score"], reverse=True)
    return ranked


def _resolve_text_name(
    texts: list[str],
    est_len: float | None,
    comparable: int,
    cap: int,
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "text": None,
        "confidence": "unknown",
        "source": None,
        "visible_text": texts[0] if texts else "",
        "length_estimate": None if est_len is None else round(est_len, 2),
        "candidates": [],
    }
    ranked = _name_matches(texts, est_len, items)
    if not ranked:
        return result
    visible = result["visible_text"]
    if not visible:
        # Only the length is known; that is not enough to name a card.
        return result
    limit = max(1, min(comparable, len(visible)))
    if cap:
        # The engine's box tells how many glyphs its reading really covers;
        # characters beyond that are guesses and must not drive the match.
        limit = max(1, min(limit, cap))
    prefix = visible[:limit]
    strict = [
        entry
        for entry in ranked
        if len(entry["name"]) >= limit and entry["name"][:limit] == prefix
    ]
    pool = strict or ranked[:5]
    result["candidates"] = [entry["name"] for entry in pool[:5]]
    result["text"] = result["candidates"][0]
    if len(strict) == 1:
        fits = est_len is not None and abs(len(strict[0]["name"]) - est_len) <= 0.5
        if limit >= 2 or (comparable >= 2 and fits):
            result["confidence"] = "confirmed"
        else:
            result["confidence"] = "likely"
    elif strict:
        result["confidence"] = "ambiguous"
    elif ranked[0]["score"] >= 0.55:
        result["confidence"] = "ambiguous"
    else:
        result["text"] = None
        result["candidates"] = []
    return result


def _art_descriptor(
    image: Image.Image,
    tile: dict[str, Any],
    row: dict[str, Any],
    card_width: float,
) -> dict[str, Any]:
    """Appearance of the uncovered part of the card illustration."""
    x, _, width, _ = tile["slot"]["pixel_xywh"]
    top = int(row["top"]) + 8
    bottom = int(row["name_row"]) - 24
    if bottom - top < 40:
        bottom = int(row["card_bottom"]) - 4
    rgb = np.asarray(image.crop((int(x), top, int(x + width), bottom)))
    scale = ART_CANONICAL_WIDTH / card_width
    resized = cv2.resize(
        rgb,
        (max(8, round(rgb.shape[1] * scale)), max(8, round(rgb.shape[0] * scale))),
        interpolation=cv2.INTER_AREA,
    )
    gray = cv2.GaussianBlur(cv2.cvtColor(resized, cv2.COLOR_RGB2GRAY), (5, 5), 0)
    hsv = cv2.cvtColor(resized, cv2.COLOR_RGB2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [24, 8], [0, 180, 0, 256])
    cv2.normalize(hist, hist)
    return {"gray": gray, "hist": hist, "width": gray.shape[1]}


def _art_distance(query: dict[str, Any], template: dict[str, Any]) -> float | None:
    """Distance over the horizontally overlapping part of two card slices.

    The slices start at the card's left edge and are already scaled to the same
    card width, so truncating to the narrower one lines the artwork up instead
    of stretching it.
    """
    width = min(query["width"], template["width"])
    height = min(query["gray"].shape[0], template["gray"].shape[0])
    if width < 60 or height < 40:
        return None
    left = query["gray"][:, :width]
    right = template["gray"][:, :width]
    if left.shape[0] != height:
        left = cv2.resize(left, (width, height))
    if right.shape[0] != height:
        right = cv2.resize(right, (width, height))
    difference = float(np.abs(left.astype(np.int16) - right.astype(np.int16)).mean())
    histogram = float(
        cv2.compareHist(query["hist"], template["hist"], cv2.HISTCMP_BHATTACHARYYA)
    )
    return 0.7 * difference / 255.0 + 0.3 * histogram


def _appearance_name(
    key: str, descriptor: dict[str, Any], templates: dict[str, dict[str, Any]]
) -> tuple[str, float, float] | None:
    """Nearest named card, if it is clearly closer than every other name."""
    distances: dict[str, float] = {}
    for template_key, template in templates.items():
        if template_key == key:
            continue
        distance = _art_distance(descriptor, template["descriptor"])
        if distance is None:
            continue
        name = template["name"]
        if distance < distances.get(name, 9.9):
            distances[name] = distance
    ranked = sorted(distances.items(), key=lambda item: item[1])
    if not ranked:
        return None
    best_name, best = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 9.9
    if best <= ART_MAX_DISTANCE and (
        best * ART_MIN_MARGIN <= second or second - best >= ART_MIN_GAP
    ):
        return best_name, best, second
    return None


def _vision_start_trusted(metric: dict[str, Any], advance: float) -> bool:
    """Whether Vision's box width matches the number of characters it read.

    When the box is much wider than the reading (it leaked into the card art)
    its left edge is not the first glyph either, so the pixel pass is better.
    """
    chars = metric.get("vision_chars") or 0
    box = metric.get("vision_width") or 0.0
    return bool(chars and box and advance > 0 and abs(box / advance - chars) <= 0.7)


def resolve_names(
    geometries: dict[str, dict[str, Any]],
    paths: dict[str, Path],
    items: list[dict[str, Any]],
) -> None:
    """Attach a ``name`` to every card tile.  OCR failures degrade gracefully."""
    crops: dict[str, Image.Image] = {}
    metrics: dict[str, dict[str, Any]] = {}
    descriptors: dict[str, dict[str, Any]] = {}
    for stem, geometry in geometries.items():
        row = geometry["bench_row"]
        if not row or not geometry["tiles"]:
            continue
        image = Image.open(paths[stem]).convert("RGB")
        rgb = np.asarray(image)
        card_width = max(tile["slot"]["pixel_xywh"][2] for tile in geometry["tiles"])
        for tile in geometry["tiles"]:
            if tile["role"] != "card":
                continue
            key = f"{stem}:{tile['label']}"
            x, _, width, _ = tile["slot"]["pixel_xywh"]
            metrics[key] = {
                "start": name_text_start(rgb, x, x + width, row["name_row"], card_width),
                "visible": width,
                "card_width": card_width,
                "stem": stem,
            }
            crops[key] = name_crop(image, tile, row["name_row"])
            descriptors[key] = _art_descriptor(image, tile, row, card_width)
    if not crops:
        return
    readings = read_visible_texts(crops)
    # The OCR engine also reports where its text starts.  Keep it beside the
    # pixel estimate: each one fails on some card, and their agreement with
    # the reading itself decides which to use.
    for key, found in readings.items():
        for text, edge, box_width in found:
            if not edge:
                continue
            metric = metrics[key]
            span = metric["visible"] + 2 * NAME_PADDING
            start = round(edge * span - NAME_PADDING)
            metric["vision_start"] = max(0, min(metric["visible"], start))
            metric["vision_width"] = box_width * span
            metric["vision_chars"] = len(text)
            break

    # Calibrate the glyph advance on the last card of each row: it is fully
    # visible, so its text width and character count are both known.
    advances: dict[str, float] = {}
    for stem, geometry in geometries.items():
        row = geometry["bench_row"]
        if not row or not geometry["tiles"]:
            continue
        cards = [tile for tile in geometry["tiles"] if tile["role"] == "card"]
        key = f"{stem}:{cards[-1]['label']}"
        metric = metrics[key]
        name = None
        for text, _, _ in readings.get(key, []):
            name = _full_card_name(text, items)
            if name:
                break
        start = metric["start"]
        vision_start = metric.get("vision_start")
        if vision_start is not None and _vision_start_trusted(
            metric, NAME_ADVANCE_RATIO * metric["card_width"]
        ):
            start = vision_start
        if name and start is not None:
            advances[stem] = (metric["card_width"] - 2 * start) / len(name)
        else:
            advances[stem] = NAME_ADVANCE_RATIO * metric["card_width"]

    names: dict[str, dict[str, Any]] = {}
    for key, metric in metrics.items():
        advance = advances.get(metric["stem"], NAME_ADVANCE_RATIO * metric["card_width"])
        start = metric["start"]
        vision_start = metric.get("vision_start")
        if vision_start is not None and _vision_start_trusted(metric, advance):
            start = vision_start
        est_len = None
        comparable = 0
        cap = 0
        if start is not None and advance > 0:
            est_len = (metric["card_width"] - 2 * start) / advance
            comparable = max(0, int(math.floor((metric["visible"] - start) / advance)))
            box_width = metric.get("vision_width") or 0.0
            if box_width:
                cap = max(1, int(round(box_width / advance)))
        names[key] = _resolve_text_name(
            [text for text, _, _ in readings.get(key, [])],
            est_len,
            comparable,
            cap,
            items,
        )

    templates = {
        key: {"name": info["text"], "descriptor": descriptors[key]}
        for key, info in names.items()
        if info["confidence"] == "confirmed" and info["text"]
    }
    for key, info in names.items():
        if info["confidence"] == "confirmed":
            continue
        match = _appearance_name(key, descriptors[key], templates)
        if match is None:
            continue
        art_name, distance, _ = match
        info["art_distance"] = round(distance, 3)
        if info["text"] == art_name:
            info["confidence"] = "confirmed"
            info["source"] = "ocr+card-art"
        else:
            if info["text"] and info["text"] not in info["candidates"]:
                info["candidates"].append(info["text"])
            info["text"] = art_name
            info["confidence"] = "appearance"
            info["source"] = "card-art"
        info["candidates"] = [art_name] + [
            candidate for candidate in info["candidates"] if candidate != art_name
        ][:4]

    for info in names.values():
        if info["text"] and info["source"] is None:
            info["source"] = "ocr"

    for stem, geometry in geometries.items():
        for tile in geometry["tiles"]:
            if tile["role"] != "card":
                continue
            tile["name"] = names[f"{stem}:{tile['label']}"]


def _tag(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, font, fill, background) -> None:
    left, top = xy
    bbox = draw.textbbox((0, 0), text, font=font)
    draw.rounded_rectangle(
        [left - 5, top - 2, left + (bbox[2] - bbox[0]) + 5, top + (bbox[3] - bbox[1]) + 3],
        radius=4,
        fill=background,
    )
    draw.text((left, top - bbox[1]), text, font=font, fill=fill)


def _tile_label(tile: dict[str, Any]) -> tuple[str, tuple[int, int, int]]:
    """Slot label plus the resolved name, with a confidence marker."""
    label = tile["label"]
    info = tile.get("name")
    if not info:
        return label, COLORS["tile"]
    text = info.get("text")
    if not text:
        return f"{label} ?", (150, 155, 162)
    confidence = info.get("confidence")
    if confidence == "confirmed":
        return f"{label} {text}", COLORS["tile"]
    if confidence == "appearance":
        return f"{label} {text}*", COLORS["passive"]
    return f"{label} {text}?", COLORS["name"]


def annotate(geometry: dict[str, Any], path: Path, destination: Path) -> Image.Image:
    """Draw the annotated full screenshot and the 2x bench-row crop."""
    image = Image.open(path).convert("RGB")
    width, height = image.size
    legend_height = 118
    canvas = Image.new("RGB", (width, height + legend_height), (18, 20, 24))
    canvas.paste(image, (0, 0))
    draw = ImageDraw.Draw(canvas)
    font = load_font(22)
    legend_font = load_font(24)

    pane = geometry["passive_pane"]["pixel_xywh"]
    draw.rectangle(
        [pane[0], pane[1], pane[0] + pane[2], pane[1] + pane[3]],
        outline=COLORS["passive"],
        width=4,
    )
    _tag(
        draw,
        (pane[0] + 6, pane[1] - 34),
        "被动 究极弩炮",
        font,
        COLORS["passive"],
        (0, 0, 0),
    )

    for tile in geometry["tiles"]:
        slot = tile["slot"]["pixel_xywh"]
        draw.rectangle(
            [slot[0], slot[1], slot[0] + slot[2], slot[1] + slot[3]],
            outline=COLORS["tile"],
            width=4,
        )
        label, label_color = _tile_label(tile)
        _tag(draw, (slot[0] + 4, slot[1] - 34), label, font, label_color, (0, 0, 0))

        band = tile["name_band"]["pixel_xywh"]
        draw.rectangle(
            [band[0], band[1], band[0] + band[2], band[1] + band[3]],
            outline=COLORS["name"],
            width=3,
        )
        badge = tile["quality_badge"]
        if badge:
            rect = badge["pixel_xywh"]
            draw.rectangle(
                [rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3]],
                outline=COLORS["badge"],
                width=3,
            )

    _draw_legend(draw, geometry, legend_font, width, height)
    canvas.save(destination / f"{path.stem}.png")

    row = geometry["bench_row"]
    crop_box = (
        max(0, pane[0] - 20),
        max(0, (row["top"] if row else pane[1]) - 56),
        min(width, (row["row_end"] if row else pane[0] + pane[2]) + 24),
        min(
            height,
            max(pane[1] + pane[3], row["card_bottom"] if row else 0) + 24,
        ),
    )
    row_crop = canvas.crop(crop_box)
    row_crop = row_crop.resize((row_crop.width * 2, row_crop.height * 2), Image.LANCZOS)
    row_crop.save(destination / f"{path.stem}_row.png")
    return canvas


def _draw_legend(draw, geometry, font, width: int, height: int) -> None:
    row = geometry["bench_row"]
    top = height + 14
    x = 26
    items = (
        ("tile", "牌位"),
        ("name", "名称文字"),
        ("badge", "品阶/等级徽章"),
        ("passive", "被动：究极弩炮"),
    )
    for key, label in items:
        draw.rectangle([x, top + 4, x + 22, top + 26], fill=COLORS[key])
        draw.text((x + 32, top), label, font=font, fill=(235, 238, 242))
        x += 32 + int(draw.textlength(label, font=font)) + 54

    explain = "名称：白=已确认 · 蓝*=卡面匹配 · 黄?=待确认 · ?=不可读"
    draw.text((x + 10, top), explain, font=font, fill=(190, 195, 202))

    if row:
        named = [tile["name"] for tile in geometry["tiles"] if tile.get("name")]
        confirmed = sum(1 for info in named if info["confidence"] == "confirmed")
        by_art = sum(1 for info in named if info["confidence"] == "appearance")
        resolved = sum(1 for info in named if info["text"])
        summary = (
            f"备战 {geometry['card_count']} 张 · 牌位 {row['tile_count']} 个"
            f"（{'含武器位' if row['has_weapon_slot'] else '无武器位'}）"
            f" · 牌宽 {row['pitch']:.1f}px"
            f" · 名称行 y≈{row['name_row']}"
        )
        if named:
            summary += (
                f" · 名称 {resolved}/{len(named)}"
                f"（OCR 确认 {confirmed} · 卡面匹配 {by_art}）"
            )
        summary += " · 坐标见 bench_regions.json"
    else:
        summary = "备战席为空，仅显示被动：究极弩炮 · 坐标见 bench_regions.json"
    draw.text((26, top + 46), summary, font=font, fill=(190, 195, 202))


def main() -> None:
    parser = argparse.ArgumentParser(description="标注备战席关键信息位置")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="截图目录")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="标注输出目录")
    parser.add_argument("--no-names", action="store_true", help="跳过卡牌名称识别")
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    screenshots = sorted(
        (path for path in args.source.glob("*.png") if path.stem.isdigit()),
        key=lambda path: int(path.stem),
    )
    all_geometry: dict[str, Any] = {path.stem: analyse(path) for path in screenshots}
    if not args.no_names and screenshots:
        items = load_catalog_items()
        resolve_names(
            all_geometry, {path.stem: path for path in screenshots}, items
        )

    for path in screenshots:
        geometry = all_geometry[path.stem]
        annotate(geometry, path, args.output)
        row = geometry["bench_row"]
        if row:
            print(
                f"{path.name}: 牌位 {row['tile_count']}（含武器位={row['has_weapon_slot']}）"
                f" 牌宽={row['pitch']:.1f} 名称行={row['name_row']} "
                f"top={row['top']} bottom={row['card_bottom']}"
            )
            named = [tile for tile in geometry["tiles"] if "name" in tile]
            if named:
                print("   " + " ".join(_tile_label(tile)[0] for tile in named))
        else:
            print(f"{path.name}: 空备战席，仅被动区")

    payload = {"schema": "wanxiangqi-bench-regions/v1", "images": all_geometry}
    (args.output / "bench_regions.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"已写入 {args.output}/bench_regions.json 及 {len(screenshots)} 组标注图")


if __name__ == "__main__":
    main()
