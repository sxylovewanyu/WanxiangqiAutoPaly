#!/usr/bin/env python3
"""Capture the game screen and report recognized cards and player stats."""

from __future__ import annotations

import argparse
import difflib
import functools
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from wanxiangqi_timing import log_timing, timed
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Sequence

from wanxiangqi_env import ensure_dependencies

ensure_dependencies()

try:
    from PIL import Image, ImageOps
except ImportError:
    print("缺少 Pillow，请先运行：python3 -m pip install -r requirements.txt", file=sys.stderr)
    raise SystemExit(1)

try:
    import cv2
    import numpy as np
except ImportError:
    print(
        "缺少 numpy/opencv，请先运行：python3 -m pip install -r requirements.txt",
        file=sys.stderr,
    )
    raise SystemExit(1)


from wanxiangqi.config import read_json
from wanxiangqi.geometry import crop_box, scale_regions_for_image
from wanxiangqi.paths import ROOT
from wanxiangqi.text import normalize
from wanxiangqi import s2_catalog

DATA_FILES = {
    "英雄": ROOT / "data" / "hero.json",
    "效果牌": ROOT / "data" / "effect.json",
    "装备": ROOT / "data" / "equipment.json",
    "天赋牌": ROOT / "data" / "talent.json",
}
MAX_WORKERS = max(2, min(8, os.cpu_count() or 4))
DIGITS = "0123456789"


@functools.lru_cache(maxsize=1)
def load_catalogs() -> dict[str, list[dict[str, Any]]]:
    """卡牌目录只解析一次，全程复用（文件是静态的）。

    以前每次调用都重新 json.loads 一遍；``_INDEX_CACHE`` 又按
    ``id(catalogs)`` 缓存索引，会一直攥住每一份新目录，长时间运行会
    积累内存。现在全局只有一份目录，缓存键也稳定。
    """
    catalogs: dict[str, list[dict[str, Any]]] = {}
    for category, path in DATA_FILES.items():
        payload = read_json(path, "卡牌目录")
        items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            raise RuntimeError(f"卡牌目录格式无效，缺少 items 数组：{path}")
        kind = {"英雄":"hero", "效果牌":"effect", "装备":"equipment", "天赋牌":"talent"}[category]
        current = s2_catalog.ordinary_items(kind)
        # Keep the source JSON unmodified; existing strategy uses the older
        # equipmentType key while the S2 official schema calls it combatCategory.
        catalogs[category] = [dict(item, equipmentType=item.get("combatCategory"))
                              if category == "装备" else item for item in current]
    return catalogs


# 2026-12-04 新版备战席（小图标）：卡牌贴在画面底边，牌名只露出下半行。
# 卡牌宽度不是固定的：数量 ≤9 时保持最大宽度并整体居中；≥10 时把整条
# 卡牌区（x 0.1795~0.8855）均分，卡片随数量变窄。下面的模型用于 live
# 识别和 ``detect_bench_slots``。
BENCH_ROW_SEARCH = (0.13, 0.845, 0.77, 0.155)
BENCH_CARD_MAX_WIDTH = 0.0727
BENCH_ROW_FULL_LEFT = 0.1795
BENCH_ROW_FULL_RIGHT = 0.8855
BENCH_ROW_MIN_TOP = 0.86
BENCH_NAME_Y = 0.940
BENCH_NAME_HEIGHT = 0.060
BENCH_CARD_TOP = 0.889
BENCH_CARD_HEIGHT = 0.111


def _horizontal_runs(active: np.ndarray, minimum: int) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for index, value in enumerate(list(active) + [False]):
        if value and start is None:
            start = index
        elif not value and start is not None:
            if index - start >= minimum:
                runs.append((start, index))
            start = None
    return runs


def bench_row_layout(image: Image.Image) -> dict[str, Any] | None:
    """新版备战席的整行几何（归一化）。

    返回 ``{top, left, right, width, count}``；不是新版布局（底部没有贴边
    的卡牌行）时返回 ``None``。卡牌数量用整行宽度 + 卡边周期推断：
    数量 ≤9 时卡片保持最大宽度、整行居中；≥10 时卡片缩窄铺满整条卡牌区。
    """
    width, height = image.size
    gray = np.asarray(image.convert("L"), dtype=np.int16)
    x0, x1 = int(BENCH_ROW_SEARCH[0] * width), int((BENCH_ROW_SEARCH[0] + BENCH_ROW_SEARCH[2]) * width)
    y0 = int(BENCH_ROW_SEARCH[1] * height)
    y1 = min(height - 3, int((BENCH_ROW_SEARCH[1] + BENCH_ROW_SEARCH[3]) * height))
    if y1 <= y0 or x1 <= x0:
        return None
    # 卡牌顶边是一条横贯卡牌的亮/暗分界线。逐行看“上方 vs 下方”的列梯度，
    # 把连续的强梯度列并成卡牌段；选卡牌段总宽最大的那一行作为顶边。
    min_gap = max(3, round(width * 0.006))
    min_span = max(6, round(width * 0.01))
    top_low = max(y0, int(height * 0.876))
    top_high = min(y1, int(height * 0.902))
    best: tuple[int, int, list[tuple[int, int]]] | None = None
    for top in range(top_low, top_high):
        above = gray[max(0, top - 3) : top, x0:x1].mean(axis=0)
        below = gray[top + 1 : min(height, top + 6), x0:x1].mean(axis=0)
        active = np.abs(below - above) >= 26
        runs = _horizontal_runs(active, 4)
        merged: list[list[int]] = []
        for run_left, run_right in runs:
            if merged and run_left - merged[-1][1] <= min_gap:
                merged[-1][1] = run_right
            else:
                merged.append([run_left, run_right])
        spans = [
            (x0 + run_left, x0 + run_right)
            for run_left, run_right in merged
            if run_right - run_left >= min_span and x0 + run_left >= width * 0.15
        ]
        support = sum(span[1] - span[0] for span in spans)
        if spans and (best is None or support > best[1]):
            best = (top, support, spans)
    if best is None or best[1] < width * 0.03:
        return None
    top, support, spans = best
    top_fraction = top / height
    if top_fraction < BENCH_ROW_MIN_TOP:
        return None

    left = min(span[0] for span in spans)
    right = max(span[1] for span in spans)
    # 空备战席：顶边下方没有明亮/彩色的卡面，别把棋盘边缘当成卡牌。
    card_area = gray[top + 3 : min(height, top + 30), left:right]
    if card_area.size == 0 or float(card_area.mean()) < 45:
        return None
    row_width = right - left
    if row_width < width * 0.03:
        return None

    max_card_px = BENCH_CARD_MAX_WIDTH * width
    if row_width <= 9.3 * max_card_px:
        count = max(1, min(9, round(row_width / max_card_px)))
        card_width = row_width / count
        centre = (left + right) / 2
        left = centre - count * card_width / 2
        right = centre + count * card_width / 2
    else:
        # 满排：右侧最后一张可能被悬浮/说明遮住，顶边量短了；按整条卡牌区
        # 的固定右边界补齐（左边界保留实测值，左侧秘技卡会把整行推到左边）。
        right = max(right, BENCH_ROW_FULL_RIGHT * width)
        row_width = right - left
        band_top = min(height - 4, top + 4)
        card_band = gray[band_top:height, max(0, int(left)) : min(width, int(right))]
        if card_band.shape[0] < 8 or card_band.shape[1] < 20:
            return None
        edges = np.abs(np.diff(card_band, axis=1)).mean(axis=0).astype(np.float64)
        edges -= edges.mean()
        correlation = np.correlate(edges, edges, "full")[len(edges) - 1 :]
        if correlation[0] <= 0:
            return None
        correlation = correlation / correlation[0]
        low = max(12, int(row_width / 15.5))
        high = min(len(correlation) - 1, int(row_width / 8.8))
        if high <= low:
            return None
        pitch = low + int(correlation[low:high].argmax())
        count = max(10, min(14, round(row_width / pitch)))
        card_width = (right - left) / count

    return {
        "top": top / height,
        "left": left / width,
        "right": right / width,
        "width": card_width / width,
        "count": count,
    }


# 2026-12-08 用户提供 0~14 张卡的真值标注（config/bench_hand_cards.json，
# 2048×1281 归一化）。实测对照（233432 帧，7 张含秘技卡）：普通卡的槽位
# 与真值分毫不差；秘技卡（无穷镜像等）比普通卡宽、向左溢出约 50px，
# 但相邻卡槽位置不变，真值槽中心仍落在卡面上，可直接用作点击/拖拽中心。
BENCH_GT_PATH = ROOT / "config" / "bench_hand_cards.json"
_BENCH_GT_CACHE: dict[int, list[tuple[float, float, float, float]]] | None = None


def bench_gt_table() -> dict[int, list[tuple[float, float, float, float]]]:
    """0~14 张卡的真值卡位（归一化 xyxy），按卡数索引；文件缺失时返回空。"""
    global _BENCH_GT_CACHE
    if _BENCH_GT_CACHE is None:
        table: dict[int, list[tuple[float, float, float, float]]] = {}
        try:
            data = json.loads(BENCH_GT_PATH.read_text(encoding="utf-8"))
            if isinstance(data.get("rows"), list):
                # 2026-12-08 新标注格式：rows[].cards[].bbox_xyxy_normalized
                for row in data["rows"]:
                    count = int(row.get("card_count", -1))
                    boxes = []
                    for card in row.get("cards", []):
                        bbox = card.get("bbox_xyxy_normalized")
                        if bbox is None:
                            bbox = card.get("normalized_bbox")
                        if bbox is None:
                            continue
                        boxes.append(tuple(float(v) for v in bbox[:4]))
                    boxes.sort(key=lambda box: box[0])
                    table[count] = boxes
                # 没标注 0 张的图片，但“0 张 = 没有卡位”是确定的。
                table.setdefault(0, [])
            else:
                # 旧标注格式：images[].cards[].normalized_bbox / bbox
                for entry in data.get("images", []):
                    count = int(entry.get("card_count", -1))
                    size = entry.get("image_size") or [
                        float(data["image_size"]["width"]),
                        float(data["image_size"]["height"]),
                    ]
                    boxes = []
                    for card in entry.get("cards", []):
                        bbox = card.get("normalized_bbox") or [
                            card["bbox"][0] / size[0],
                            card["bbox"][1] / size[1],
                            card["bbox"][2] / size[0],
                            card["bbox"][3] / size[1],
                        ]
                        boxes.append(tuple(float(value) for value in bbox[:4]))
                    boxes.sort(key=lambda box: box[0])
                    table[count] = boxes
        except (OSError, ValueError, KeyError, TypeError):
            table = {}
        _BENCH_GT_CACHE = table
    return _BENCH_GT_CACHE


def bench_gt_slots(count: int) -> list[tuple[float, float, float, float]] | None:
    """``count`` 张卡时的真值卡位（归一化 xyxy）；没有真值时返回 None。"""
    boxes = bench_gt_table().get(int(count))
    return list(boxes) if boxes else None


def detect_bench_slots(
    image: Image.Image, search_region: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """备小图标版式的备战席卡位；找不到卡牌行时返回空列表。

    ``search_region`` 只为旧调用方签名保留，不再使用——卡位由
    ``bench_row_layout`` 按卡牌顶边/贴底边框动态推断。
    """
    layout = bench_row_layout(image)
    if not layout or layout["count"] <= 0:
        return []
    count = int(layout["count"])
    slots: list[dict[str, Any]] = []
    gt = bench_gt_slots(count)
    if gt:
        # 真值卡位优先：普通卡槽位与真值一致，秘技卡只是向左溢出渲染，
        # 槽中心仍可用。真值缺失（0 张/文件损坏）时退回均分模型。
        for index, (x0, y0, x1, y1) in enumerate(gt):
            x, y, card_width, height = x0, y0, x1 - x0, y1 - y0
            slots.append(
                {
                    "name": f"备战区牌位 {index + 1}",
                    "xywh": [x, y, card_width, height],
                    "name_region": {
                        "name": f"备战区牌位 {index + 1} 名称",
                        "xywh": [x, BENCH_NAME_Y, card_width, BENCH_NAME_HEIGHT],
                    },
                }
            )
        return slots
    card_width = float(layout["width"])
    left = float(layout["left"])
    for index in range(count):
        x = left + index * card_width
        slots.append(
            {
                "name": f"备战区牌位 {index + 1}",
                "xywh": [x, layout["top"], card_width, 1 - layout["top"]],
                "name_region": {
                    "name": f"备战区牌位 {index + 1} 名称",
                    "xywh": [x, BENCH_NAME_Y, card_width, BENCH_NAME_HEIGHT],
                },
            }
        )
    return slots


# ---------------------------------------------------------------------------
# OCR engine
# ---------------------------------------------------------------------------


@dataclass
class OcrTask:
    key: str
    image: Image.Image
    psm: int = 6
    lang: str = "chi_sim"
    whitelist: str | None = None


def _run_tesseract(task: OcrTask) -> tuple[str, str]:
    from wanxiangqi_lineups import ali_mode
    if ali_mode:
        return task.key, ""
    buffer = BytesIO()
    task.image.save(buffer, format="PNG")
    command = [
        "tesseract",
        "stdin",
        "stdout",
        "-l",
        task.lang,
        "--psm",
        str(task.psm),
    ]
    if task.whitelist:
        command.extend(["-c", f"tessedit_char_whitelist={task.whitelist}"])
    try:
        result = subprocess.run(
            command,
            input=buffer.getvalue(),
            capture_output=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return task.key, ""
    if result.returncode != 0:
        return task.key, ""
    return task.key, result.stdout.decode("utf-8", errors="replace").strip()


def ocr_tasks(tasks: Sequence[OcrTask], *, workers: int | None = None) -> dict[str, str]:
    """Run independent OCR jobs concurrently; tesseract is a subprocess per job."""
    from wanxiangqi_lineups import ali_mode
    if ali_mode:
        return {task.key: "" for task in tasks}
    unique: dict[str, OcrTask] = {}
    for task in tasks:
        unique.setdefault(task.key, task)
    if not unique:
        return {}
    worker_count = min(workers or MAX_WORKERS, len(unique))
    results: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        for key, text in pool.map(_run_tesseract, unique.values()):
            results[key] = text
    return results


def _crop(image: Image.Image, region: dict[str, Any]) -> Image.Image:
    return image.crop(crop_box(image, region))


def _hsv(image: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2HSV)


def _binary_text(mask: np.ndarray) -> Image.Image:
    """Turn a ``True == text`` mask into black text on a white background."""
    return Image.fromarray((255 - mask.astype(np.uint8) * 255))


def _white_text_mask(image: Image.Image, vmin: int, smax: int) -> np.ndarray:
    hsv = _hsv(image)
    return (hsv[:, :, 2] >= vmin) & (hsv[:, :, 1] <= smax)


def _bright_mask(image: Image.Image, vmin: int) -> np.ndarray:
    return _hsv(image)[:, :, 2] >= vmin


def _cyan_text_mask(image: Image.Image, delta: int = 10) -> np.ndarray:
    rgb = np.asarray(image.convert("RGB")).astype(np.int16)
    red, green, blue = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    return (blue > red + delta) & (green > red + delta // 2) & (blue > 120)


def _resize(image: Image.Image, scale: int) -> Image.Image:
    if scale == 1:
        return image
    return image.resize(
        (max(1, image.width * scale), max(1, image.height * scale)),
        Image.Resampling.LANCZOS,
    )


def _expand_region(
    region: dict[str, Any], dx: float, top: float, bottom: float
) -> dict[str, Any]:
    x, y, width, height = region["xywh"]
    return {
        "name": region.get("name", "OCR 区域"),
        "xywh": [x - dx, y - top, width + 2 * dx, height + top + bottom],
    }


SHOP_NAME_VARIANTS = {
    "tight": (0.004, 0.018, 0.004, "white", (200, 60)),
    "wide": (0.008, 0.030, 0.010, "white", (200, 60)),
    "loose": (0.004, 0.018, 0.004, "white", (160, 140)),
    "cyan": (0.004, 0.018, 0.004, "cyan", None),
}
SHOP_NAME_PHASES = (("tight", "wide"), ("loose", "cyan"))


def _shop_name_tasks(
    image: Image.Image,
    name_region: dict[str, Any],
    prefix: str,
    phase: int,
) -> list[OcrTask]:
    tasks: list[OcrTask] = []
    names = SHOP_NAME_PHASES[0] if phase == 1 else SHOP_NAME_PHASES[1]
    for variant in names:
        dx, top, bottom, kind, params = SHOP_NAME_VARIANTS[variant]
        crop = _crop(image, _expand_region(name_region, dx, top, bottom))
        if kind == "cyan":
            mask = _cyan_text_mask(crop)
        else:
            mask = _white_text_mask(crop, params[0], params[1])
        tasks.append(
            OcrTask(
                key=f"{prefix}:{variant}",
                image=_binary_text(mask),
                psm=6,
                lang="chi_sim",
            )
        )
    if phase == 2:
        # Some plates fall apart under the line-based layout models but read
        # fine as sparse text (e.g. 干将莫屠 instead of 二将莫收).
        dx, top, bottom, _, params = SHOP_NAME_VARIANTS["wide"]
        crop = _crop(image, _expand_region(name_region, dx, top, bottom))
        tasks.append(
            OcrTask(
                key=f"{prefix}:sparse",
                image=_binary_text(_white_text_mask(crop, params[0], params[1])),
                psm=11,
                lang="chi_sim",
            )
        )
    return tasks


def _vision_name_match(
    image: Image.Image,
    name_region: dict[str, Any],
    catalogs: dict[str, list[dict[str, Any]]],
    categories: tuple[str, ...],
) -> tuple[tuple[str, dict[str, Any], float] | None, str]:
    """Fallback name reading through the macOS Vision helper.

    小图标版式的牌名很小，Tesseract 常只读到一两个字；``annotate_bench``
    的 Vision 读数明显更稳。只在 Tesseract 失败时调用，旧画幅不受影响。
    """
    try:
        from annotate_bench import read_visible_texts
    except Exception:
        return None, ""
    crop = _crop(image, name_region)
    try:
        readings = read_visible_texts(
            {"r": crop}, cjk_only=False, dedupe=False
        )["r"]
    except Exception:
        return None, ""
    best: tuple[float, tuple[str, dict[str, Any], float], str] | None = None
    longest = ""
    for text, _left, width_fraction in readings:
        cleaned = str(text).strip()
        if width_fraction <= 0 or not cleaned:
            continue
        if len(clean_ocr_name(cleaned)) > len(clean_ocr_name(longest)):
            longest = cleaned
        match = resolve_card(
            cleaned,
            catalogs,
            categories,
            match_effects=False,
            match_partial_names=True,
        )
        if match is None:
            continue
        if best is None or match[2] > best[0]:
            best = (match[2], match, cleaned)
    if best is not None:
        return best[1], best[2]
    return None, longest


def _bench_name_tasks(
    image: Image.Image,
    name_region: dict[str, Any],
    prefix: str,
    phase: int,
) -> list[OcrTask]:
    """Small bench labels are white/cyan on a busy illustration."""
    crop = _crop(image, name_region)
    top = int(crop.height * 0.35)
    bottom = int(crop.height * 0.92)
    if bottom - top < 3:
        return []
    crop = crop.crop((0, top, crop.width, bottom))

    tasks: list[OcrTask] = []
    if phase == 1:
        tasks.append(
            OcrTask(
                key=f"{prefix}:loose",
                image=_binary_text(_bright_mask(crop, 140)),
                psm=11,
                lang="chi_sim",
            )
        )
    else:
        gray = ImageOps.autocontrast(crop.convert("L"))
        tasks.append(OcrTask(f"{prefix}:gray", gray, psm=11, lang="chi_sim"))
        gray_array = np.asarray(gray)
        _, thresholded = cv2.threshold(
            gray_array, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
        )
        tasks.append(
            OcrTask(
                f"{prefix}:otsu",
                Image.fromarray(255 - thresholded),
                psm=11,
                lang="chi_sim",
            )
        )
    return tasks


def _text_task(
    image: Image.Image,
    region: dict[str, Any],
    key: str,
    *,
    psm: int,
    lang: str = "chi_sim",
    scale: int = 1,
    threshold: int | None = None,
    white: tuple[int, int] | None = None,
    whitelist: str | None = None,
) -> OcrTask:
    crop = _crop(image, region)
    if white is not None:
        prepared = _binary_text(_white_text_mask(crop, white[0], white[1]))
    else:
        prepared = ImageOps.autocontrast(crop.convert("L"))
        if threshold is not None:
            prepared = prepared.point(lambda value: 255 if value > threshold else 0)
    return OcrTask(key, _resize(prepared, scale), psm=psm, lang=lang, whitelist=whitelist)


def ocr_region(
    image: Image.Image,
    region: dict[str, Any],
    *,
    psm: int = 6,
    scale: int = 3,
    threshold: int | None = None,
    language: str = "chi_sim+eng",
    whitelist: str | None = None,
    resample: Image.Resampling | None = None,
    grayscale_before_resize: bool = False,
) -> str:
    """Compatibility helper: preprocess one region and OCR it in one call."""
    from wanxiangqi_lineups import ali_mode
    if ali_mode:
        return ""
    box = crop_box(image, region)
    cropped = image.crop(box).convert("L" if grayscale_before_resize else "RGB")
    resize_options = {"resample": resample} if resample is not None else {}
    cropped = cropped.resize(
        (max(1, cropped.width * scale), max(1, cropped.height * scale)),
        **resize_options,
    )
    cropped = cropped.convert("L")
    if threshold is not None:
        cropped = cropped.point(lambda value: 255 if value > threshold else 0)
    else:
        cropped = ImageOps.autocontrast(cropped)
    return _run_tesseract(
        OcrTask("legacy", cropped, psm=psm, lang=language, whitelist=whitelist)
    )[1]


# ---------------------------------------------------------------------------
# Card matching
# ---------------------------------------------------------------------------


_INDEX_CACHE: dict[tuple[int, tuple[str, ...]], list[tuple[str, dict[str, Any], str, str]]] = {}


def _catalog_entries(
    catalogs: dict[str, list[dict[str, Any]]], categories: Sequence[str]
) -> list[tuple[str, dict[str, Any], str, str]]:
    """Return (category, item, normalized name, normalized effect) once per catalog."""
    key = (id(catalogs), tuple(categories))
    cached = _INDEX_CACHE.get(key)
    if cached is not None:
        return cached
    entries: list[tuple[str, dict[str, Any], str, str]] = []
    for category in categories:
        for item in catalogs[category]:
            name = normalize(str(item.get("name", "")))
            if not name:
                continue
            effect = normalize(
                str(item.get("original") or item.get("formal") or "")
            )
            entries.append((category, item, name, effect))
    _INDEX_CACHE[key] = entries
    return entries


def _name_score(source: str, target: str) -> float:
    """Similarity that tolerates one misread ideograph in a short OCR title."""
    if not source or not target:
        return 0.0
    if target in source:
        return 1.0
    ratio = difflib.SequenceMatcher(None, target, source).ratio()
    if len(source) <= 12:
        overlap = len(set(target) & set(source)) / len(target)
        ratio = max(ratio, overlap)
    return ratio


def resolve_card(
    text: str,
    catalogs: dict[str, list[dict[str, Any]]],
    categories: tuple[str, ...],
    *,
    match_effects: bool = True,
    match_partial_names: bool = False,
) -> tuple[str, dict[str, Any], float] | None:
    source = normalize(text)
    if not source:
        return None
    entries = _catalog_entries(catalogs, categories)
    # User/strategy short names are exact aliases of current IDs, never S1 cards.
    for category, item, _, _ in entries:
        if category == "英雄" and s2_catalog.exact_hero_alias(text, item):
            return category, item, 1.0

    exact: list[tuple[int, str, dict[str, Any]]] = []
    for category, item, name, _ in entries:
        if name in source:
            exact.append((len(name), category, item))
    if exact:
        _, category, item = max(exact, key=lambda candidate: candidate[0])
        return category, item, 1.0

    scored: list[tuple[float, int, str, dict[str, Any]]] = []
    for category, item, name, _ in entries:
        score = _name_score(source, name)
        if score > 0:
            scored.append((score, len(name), category, item))
    scored.sort(key=lambda candidate: (candidate[0], candidate[1]), reverse=True)

    if scored:
        best_score, best_length, category, item = scored[0]
        runner_up = scored[1][0] if len(scored) > 1 else 0.0
        # Two-character names are too easy to hit by accident, so require an
        # almost exact read for them.
        minimum = 0.99 if best_length <= 2 else 0.66
        if best_score >= minimum and (
            best_score >= 0.95 or best_score - runner_up >= 0.12
        ):
            return category, item, best_score

    if match_effects:
        effects: list[tuple[float, str, dict[str, Any]]] = []
        for category, item, _, effect in entries:
            if not effect:
                continue
            effects.append(
                (difflib.SequenceMatcher(None, source, effect).ratio(), category, item)
            )
        effects.sort(key=lambda candidate: candidate[0], reverse=True)
        if effects and effects[0][0] >= 0.60:
            best = effects[0]
            runner_up = effects[1][0] if len(effects) > 1 else 0.0
            if best[0] >= 0.90 or best[0] - runner_up >= 0.10:
                return best[1], best[2], best[0]
    return None


CJK_RUN = re.compile(r"[㐀-鿿0-9]{2,}")


def clean_ocr_name(text: str) -> str:
    runs = CJK_RUN.findall(text)
    if not runs:
        return ""
    return max(runs, key=len)[:12]


def _pick_name_match(
    texts: dict[str, str],
    keys: Sequence[str],
    catalogs: dict[str, list[dict[str, Any]]],
    categories: tuple[str, ...],
) -> tuple[tuple[str, dict[str, Any], float] | None, str]:
    best: tuple[float, int, tuple[str, dict[str, Any], float], str] | None = None
    fallback_text = ""
    for priority, key in enumerate(keys):
        text = texts.get(key, "")
        if len(clean_ocr_name(text)) > len(clean_ocr_name(fallback_text)):
            fallback_text = text
        match = resolve_card(
            text,
            catalogs,
            categories,
            match_effects=False,
            match_partial_names=True,
        )
        if match is None:
            continue
        candidate = (match[2], -priority, match, text)
        if best is None or candidate[:2] > best[:2]:
            best = candidate
    if best is None:
        return None, fallback_text
    return best[2], best[3]


def match_slot(
    image: Image.Image,
    region: dict[str, Any],
    catalogs: dict[str, list[dict[str, Any]]],
    categories: tuple[str, ...],
    *,
    name_region: dict[str, Any] | None = None,
    name_ocr_region: dict[str, Any] | None = None,
    name_language: str = "chi_sim+eng",
    detail_regions: list[dict[str, Any]] | None = None,
) -> tuple[tuple[str, dict[str, Any], float] | None, str]:
    """Recognize a single card. Kept as a standalone entry point for tests."""
    target = name_region or name_ocr_region
    if target is not None:
        builder = (
            _bench_name_tasks if name_ocr_region is not None else _shop_name_tasks
        )
        for phase in (1, 2):
            texts = ocr_tasks(builder(image, target, "slot", phase))
            match, text = _pick_name_match(
                texts, list(texts), catalogs, categories
            )
            if match is not None:
                return match, text

    if detail_regions:
        detail_tasks: list[OcrTask] = []
        for index, detail_region in enumerate(detail_regions):
            for psm in (6, 4):
                detail_tasks.append(
                    _text_task(
                        image,
                        detail_region,
                        f"detail:{index}:{psm}",
                        psm=psm,
                        scale=4,
                    )
                )
        texts = ocr_tasks(detail_tasks)
        combined = "\n".join(texts.values())
        match = resolve_card(combined, catalogs, categories)
        if match is not None:
            return match, combined
        return None, combined

    return None, ""


def recognize_shop_names(
    image: Image.Image,
    card_slots: Sequence[dict[str, Any]],
    catalogs: dict[str, list[dict[str, Any]]],
) -> list[tuple[tuple[str, dict[str, Any], float] | None, str]]:
    """Recognize every shop name plate, left to right.

    ``image`` must already be cropped to the game viewport, so the slots'
    normalized ``name_region`` boxes can be used as-is.  Each result is
    ``(catalog match or None, raw text)``; the same two-pass strategy as
    ``describe_screen`` is used because one tight mask is not enough for the
    cyan/low-contrast plates.
    """
    categories = ("英雄", "效果牌")
    results: list[tuple[tuple[str, dict[str, Any], float] | None, str]] = [
        (None, "") for _ in card_slots
    ]
    tasks: list[OcrTask] = []
    for index, slot in enumerate(card_slots):
        tasks.extend(
            _shop_name_tasks(image, slot["name_region"], f"shop:{index}", 1)
        )
    texts = ocr_tasks(tasks)
    unresolved: list[int] = []
    for index in range(len(card_slots)):
        prefix = f"shop:{index}"
        match, text = _pick_name_match(
            texts, [f"{prefix}:tight", f"{prefix}:wide"], catalogs, categories
        )
        if match is None:
            unresolved.append(index)
        else:
            results[index] = (match, text)

    if unresolved:
        fallback_tasks: list[OcrTask] = []
        for index in unresolved:
            fallback_tasks.extend(
                _shop_name_tasks(
                    image,
                    card_slots[index]["name_region"],
                    f"shop:{index}:p2",
                    2,
                )
            )
        fallback_texts = ocr_tasks(fallback_tasks)
        for index in unresolved:
            prefix = f"shop:{index}:p2"
            match, text = _pick_name_match(
                fallback_texts,
                [f"{prefix}:loose", f"{prefix}:cyan", f"{prefix}:sparse"],
                catalogs,
                categories,
            )
            if match is not None:
                results[index] = (match, text)
                continue
            fallback = max(
                (
                    texts.get(f"shop:{index}:tight", ""),
                    texts.get(f"shop:{index}:wide", ""),
                    fallback_texts.get(f"{prefix}:loose", ""),
                    fallback_texts.get(f"{prefix}:cyan", ""),
                    fallback_texts.get(f"{prefix}:sparse", ""),
                ),
                key=lambda value: len(clean_ocr_name(value)),
            )
            results[index] = (None, fallback)

    # Last resort: the effect line usually still names the card, e.g. an OCR
    # miss on the title plate ("二将莫收") is recovered from "干将莫邪在场时…".
    detail_slots = [
        index
        for index, (match, _) in enumerate(results)
        if match is None and card_slots[index].get("detail_regions")
    ]
    if detail_slots:
        detail_tasks = [
            _text_task(
                image,
                region,
                f"shopdetail:{index}:{position}:{psm}",
                psm=psm,
                scale=4,
            )
            for index in detail_slots
            for position, region in enumerate(card_slots[index]["detail_regions"])
            for psm in (6, 4)
        ]
        detail_texts = ocr_tasks(detail_tasks)
        for index in detail_slots:
            combined = "\n".join(
                detail_texts.get(f"shopdetail:{index}:{position}:{psm}", "")
                for position in range(len(card_slots[index]["detail_regions"]))
                for psm in (6, 4)
            )
            match = resolve_card(combined, catalogs, categories)
            if match is not None:
                results[index] = (match, combined)
    return results


def quality_text(item: dict[str, Any]) -> str:
    quality = item.get("quality")
    return f"{quality} 阶" if quality is not None else "未收录"


def price_text(item: dict[str, Any]) -> str:
    if "shopCost" in item and isinstance(item["shopCost"], dict):
        cost = item["shopCost"]
        count = cost.get("count", "未标注")
        return f"价{count}能量"
    for key in ("price", "cost"):
        if item.get(key) is not None:
            return f"价{item[key]}能量"
    return "价未收录"


def _price_task(
    image: Image.Image, region: dict[str, Any], key: str
) -> OcrTask:
    crop = _crop(image, region).convert("L")
    crop = _resize(crop, 8)
    return OcrTask(
        key,
        ImageOps.autocontrast(crop),
        psm=10,
        lang="eng",
        whitelist=DIGITS,
    )


def _parse_price(text: str) -> str:
    return first_number(text, maximum=99)


def read_shop_price(image: Image.Image, price_region: dict[str, Any]) -> str:
    primary = ocr_tasks([_price_task(image, price_region, "price")])
    price = _parse_price(primary.get("price", ""))
    if price != "未识别":
        return price

    x, y, width, height = price_region["xywh"]
    offsets = [
        (dx, dy) for dx in (-0.005, 0, 0.005) for dy in (-0.005, 0, 0.005) if dx or dy
    ]
    tasks = [
        _price_task(
            image,
            {"xywh": [x + dx, y + dy, width, height]},
            f"near:{index}",
        )
        for index, (dx, dy) in enumerate(offsets)
    ]
    texts = ocr_tasks(tasks)
    candidates = [_parse_price(texts.get(task.key, "")) for task in tasks]
    counts = {
        candidate: candidates.count(candidate)
        for candidate in candidates
        if candidate != "未识别"
    }
    if not counts:
        return "未识别"
    best = max(counts, key=counts.get)
    return best if counts[best] >= 4 else "未识别"


def card_effect(item: dict[str, Any]) -> str:
    return str(item.get("original") or item.get("formal") or "本地目录无效果说明")


def print_recognized_card(
    number: int,
    match: tuple[str, dict[str, Any], float] | None,
    ocr_text: str,
    *,
    shop_price: str | None = None,
) -> None:
    if match is None:
        raw = clean_ocr_name(ocr_text)
        if len(raw) >= 2:
            print(f"  {number}. 未收录：{raw}")
        else:
            print(f"  {number}. 未识别")
        return
    category, item, _ = match
    details = f"{item.get('name', '未命名')}·{quality_text(item)}·{category}"
    if shop_price is None:
        details += f"·{price_text(item)}"
    elif shop_price == "未识别":
        details += "·价未识别"
    else:
        details += f"·价{shop_price}能量"
    effect = re.sub(r"\s+", " ", card_effect(item)).strip()
    if effect != "本地目录无效果说明":
        details += f"·{effect[:48]}{'…' if len(effect) > 48 else ''}"
    print(f"  {number}. {details}")


def first_number(text: str, *, maximum: int = 999) -> str:
    numbers = re.findall(r"\d{1,4}", text)
    usable = [number for number in numbers if int(number) <= maximum]
    if usable:
        return usable[-1]
    return "未识别"


def refresh_cost(text: str, count_text: str = "") -> str:
    normalized = normalize(text)
    count = first_number(count_text, maximum=99)
    if count == "未识别":
        count = first_number(text, maximum=99)
    if "免费" in normalized or "费刷新" in normalized or "免刷新" in normalized:
        return f"免费×{count}次" if count != "未识别" else "免费"
    if count != "未识别":
        return f"{count}能量"
    match = re.search(r"[×xX]\s*(\d+)", text)
    if match:
        return f"{match.group(1)}能量"
    amount = first_number(text, maximum=99)
    return f"{amount}能量" if amount != "未识别" else "未识别"


# ---------------------------------------------------------------------------
# Numeric fields
# ---------------------------------------------------------------------------


def _locate_digit_group(
    crop: Image.Image,
    *,
    x_frac: float,
    vmin: int,
    rightmost: bool = True,
    aspect: float = 1.1,
) -> tuple[tuple[int, int, int, int], int] | None:
    """Find one horizontal group of tall bright components (digits)."""
    hsv = _hsv(crop)
    height, width = hsv.shape[:2]
    mask = (hsv[:, :, 2] >= vmin).astype(np.uint8)
    mask[:, : int(width * x_frac)] = 0
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8))
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)

    components: list[tuple[int, int, int, int]] = []
    margin = 2
    for index in range(1, count):
        x, y, w, h, area = (int(value) for value in stats[index])
        if h < height * 0.16 or area < 15 or h < w * aspect:
            continue
        # Ignore pieces of the panel border. Glyphs touching the top or bottom
        # are kept: the health badge sits close to the upper crop edge.
        if x <= margin or x + w >= width - margin:
            continue
        components.append((x, y, w, h))
    if not components:
        return None

    components.sort(key=lambda component: component[0])
    groups: list[list[tuple[int, int, int, int]]] = []
    for component in components:
        if groups:
            group = groups[-1]
            group_right = max(item[0] + item[2] for item in group)
            group_height = max(item[3] for item in group)
            if component[0] - group_right < group_height:
                group.append(component)
                continue
        groups.append([component])

    group = groups[-1] if rightmost else groups[0]
    x = min(item[0] for item in group)
    y = min(item[1] for item in group)
    right = max(item[0] + item[2] for item in group)
    bottom = max(item[1] + item[3] for item in group)
    return (x, y, right, bottom), vmin


def _digit_ocr_tasks(
    crop: Image.Image,
    box: tuple[int, int, int, int],
    key: str,
    *,
    threshold: int,
    psms: tuple[int, ...] = (8, 7),
    pad_ratio: float = 0.2,
) -> list[OcrTask]:
    x, y, right, bottom = box
    pad = max(1, round((bottom - y) * pad_ratio))
    piece = crop.crop(
        (
            max(0, x - pad),
            max(0, y - pad),
            min(crop.width, right + pad),
            min(crop.height, bottom + pad),
        )
    ).convert("L")
    array = np.asarray(piece)
    cutoff = max(90, threshold)
    binary = np.where(array >= cutoff, 0, 255).astype(np.uint8)
    prepared = Image.fromarray(binary)
    prepared = _resize(prepared, max(1, min(8, round(64 / max(1, prepared.height)))))
    padded = Image.new("L", (prepared.width + 24, prepared.height + 24), 255)
    padded.paste(prepared, (12, 12))
    # psm 8 (single word) is more reliable for the two-digit health/energy
    # badges, while psm 7 wins on the small upgrade glyph. Reading both and
    # taking the first valid value costs almost nothing once batched.
    return [
        OcrTask(f"{key}:{psm}", padded, psm=psm, lang="eng", whitelist=DIGITS)
        for psm in psms
    ]


def read_player_number(
    image: Image.Image,
    region: dict[str, Any],
    *,
    key: str,
    x_frac: float,
    vmin: int,
) -> list[OcrTask]:
    crop = _crop(image, region)
    if key == "player:energy":
        # 白色数字在三个通道都亮。排除左侧彩色点击圆环，避免把 10 读成 410。
        white = np.asarray(crop.convert("RGB")).min(axis=2)
        crop = Image.fromarray(white).convert("RGB")
    located = _locate_digit_group(crop, x_frac=x_frac, vmin=vmin)
    if located is None:
        return []
    box, threshold = located
    return _digit_ocr_tasks(crop, box, key, threshold=threshold, psms=(8, 7))


def _upgrade_digit_tasks(
    image: Image.Image, region: dict[str, Any], key: str
) -> list[OcrTask]:
    crop = _crop(image, region)
    located = _locate_digit_group(crop, x_frac=0.0, vmin=170, rightmost=False)
    if located is None:
        return []
    box, threshold = located
    return _digit_ocr_tasks(crop, box, key, threshold=threshold, psms=(7, 8))


def _first_digit(
    texts: dict[str, str],
    key: str,
    psms: Sequence[int],
    *,
    maximum: int,
) -> str:
    """多个 psm 的读数里挑一个。

    不能先到先得：OCR 常丢位，2026-11-29 实机能量“11”psm 8 读成“1”、
    psm 7 才是“11”，先到先得拿了“1”，和售价 3 一比误判“买不起”阿轲、
    白锁一回合商店。**位数最完整的读数先赢**（丢位比凭空多位常见），
    位数一样时按 psm 顺序取。
    """
    best = "未识别"
    best_digits = -1
    for psm in psms:
        raw = texts.get(f"{key}:{psm}", "")
        if not raw.strip():
            continue
        value = first_number(raw, maximum=maximum)
        if value == "未识别":
            continue
        if len(value) > best_digits:
            best, best_digits = value, len(value)
    return best


def _refresh_count_tasks(
    image: Image.Image, button_region: dict[str, Any], key: str
) -> list[OcrTask]:
    """Find the refresh count/fee digit; the surrounding ring is not a digit."""
    crop = _crop(image, button_region)
    hsv = _hsv(crop)
    mask = ((hsv[:, :, 2] >= 170) & (hsv[:, :, 1] <= 110)).astype(np.uint8)
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    best: tuple[int, int, int, int] | None = None
    best_score: tuple[int, int] | None = None
    for index in range(1, count):
        x, y, width, height, area = (int(value) for value in stats[index])
        if y < crop.height * 0.5:
            continue
        if not 0.07 * crop.height <= height <= 0.16 * crop.height:
            continue
        # 宽度上限按按钮区域相对值算时，区域一收紧（刷新按钮改成圆形按钮
        # 的精确框），“4”这种宽数字会被 0.09 卡掉，免费刷新次数读成 0。
        # 放宽到 0.16，仍能排除圆形描边/文字行这些更宽的形状。
        if not 0.015 * crop.width <= width <= 0.16 * crop.width:
            continue
        if height < width * 0.8 or area < 25:
            continue
        score = (height, -abs((x + width // 2) - crop.width // 2))
        if best_score is None or score > best_score:
            best_score = score
            best = (x, y, x + width, y + height)
    if best is None:
        return []
    return _digit_ocr_tasks(
        crop, best, key, threshold=170, psms=(8, 7), pad_ratio=0.05
    )


def _upgrade_gate_task(image: Image.Image, region: dict[str, Any], key: str) -> OcrTask:
    crop = _crop(image, region)
    return OcrTask(
        key,
        _binary_text(_white_text_mask(crop, 200, 45)),
        psm=6,
        lang="chi_sim",
    )


def read_upgrade_pill(
    image: Image.Image, region: dict[str, Any]
) -> tuple[bool, str]:
    """Whether the level-up pill is on screen, and its cost.

    ``image`` is the game viewport and ``region`` is ``player.upgrade``.  The
    pill only exists in some states (on 主要画面截图/备战/6.png it is absent),
    so a caller that wants to click it should check first.
    """
    gate = ocr_tasks([_upgrade_gate_task(image, region, "upgrade:gate")])
    # 王者万象棋应用里 Tesseract 常把“升级”读成“升丽/升及”，只要认到“升”
    # 就按药丸在（这一小块只有升级药丸会写“升”）。
    if "升" not in normalize(gate.get("upgrade:gate", "")):
        return False, ""
    digits = ocr_tasks(_upgrade_digit_tasks(image, region, "upgrade:cost"))
    cost = _first_digit(digits, "upgrade:cost", (7, 8), maximum=99)
    return True, cost


# ---------------------------------------------------------------------------
# Frame orchestration
# ---------------------------------------------------------------------------


class RecognitionCache:
    """Content-addressed cache: identical crops skip OCR on later frames."""

    def __init__(self) -> None:
        self._entries: dict[tuple[str, str], Any] = {}

    @staticmethod
    def fingerprint(image: Image.Image, region: dict[str, Any]) -> str:
        crop = _crop(image, region).convert("L")
        thumbnail = crop.resize((32, 32), Image.Resampling.BILINEAR)
        return hashlib.blake2b(thumbnail.tobytes(), digest_size=8).hexdigest()

    def get(self, kind: str, fingerprint: str) -> Any:
        return self._entries.get((kind, fingerprint))

    def put(self, kind: str, fingerprint: str, value: Any) -> None:
        self._entries[(kind, fingerprint)] = value


def _unique_unresolved(
    fingerprints: Sequence[str], results: Sequence[Any]
) -> dict[str, int]:
    pending: dict[str, int] = {}
    for index, (fingerprint, result) in enumerate(zip(fingerprints, results)):
        if result is None and fingerprint not in pending:
            pending[fingerprint] = index
    return pending


def describe_screen(
    image_path: Path,
    coordinates_path: Path,
    catalogs: dict[str, list[dict[str, Any]]],
    *,
    viewport: str | None = None,
    cache: RecognitionCache | None = None,
) -> None:
    try:
        config = json.loads(coordinates_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"无法读取坐标配置 {coordinates_path}: {exc}") from exc
    image = crop_viewport(Image.open(image_path).convert("RGB"), viewport)
    try:
        reference = config["reference_size"]
        regions = scale_regions_for_image(
            config["regions"],
            image.size,
            (int(reference["width"]), int(reference["height"])),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError(f"坐标配置或参考尺寸无效：{exc}") from exc

    started = time.monotonic()
    cache = cache if cache is not None else RecognitionCache()

    shop_slots = regions["shop"]["card_slots"]
    bench_slots = detect_bench_slots(image, regions["bench"]["detection"])

    shop_fps = [
        cache.fingerprint(image, slot["name_region"]) for slot in shop_slots
    ]
    price_fps = [
        cache.fingerprint(image, slot["price_region"]) for slot in shop_slots
    ]
    bench_fps = [
        cache.fingerprint(image, slot["name_region"]) for slot in bench_slots
    ]

    shop_results: list[Any] = [cache.get("shop", fp) for fp in shop_fps]
    price_results: list[Any] = [cache.get("price", fp) for fp in price_fps]
    bench_results: list[Any] = [cache.get("bench", fp) for fp in bench_fps]

    shop_categories = ("英雄", "效果牌")
    bench_categories = ("英雄", "效果牌", "装备", "天赋牌")

    pending_shop = _unique_unresolved(shop_fps, shop_results)
    pending_bench = _unique_unresolved(bench_fps, bench_results)
    pending_prices = _unique_unresolved(price_fps, price_results)

    # Phase 1: primary name variants + prices + player fields in one batch.
    tasks: list[OcrTask] = []
    for fingerprint, index in pending_shop.items():
        tasks.extend(
            _shop_name_tasks(
                image, shop_slots[index]["name_region"], f"shop:{fingerprint}", 1
            )
        )
    for fingerprint, index in pending_bench.items():
        tasks.extend(
            _bench_name_tasks(
                image, bench_slots[index]["name_region"], f"bench:{fingerprint}", 1
            )
        )
    for fingerprint, index in pending_prices.items():
        tasks.append(
            _price_task(image, shop_slots[index]["price_region"], f"price:{fingerprint}")
        )

    health_region = regions["player"]["health"]
    health_fp = cache.fingerprint(image, health_region)
    health_cached = cache.get("health", health_fp)
    if health_cached is None:
        tasks.extend(
            read_player_number(
                image,
                health_region,
                key="player:health",
                x_frac=0.25,
                vmin=115,
            )
        )

    energy_region = regions["player"]["energy"]
    energy_fp = cache.fingerprint(image, energy_region)
    energy_cached = cache.get("energy", energy_fp)
    if energy_cached is None:
        tasks.extend(
            read_player_number(
                image,
                energy_region,
                key="player:energy",
                x_frac=0.20,
                vmin=160,
            )
        )

    upgrade_region = regions["player"]["upgrade"]
    upgrade_fp = cache.fingerprint(image, upgrade_region)
    upgrade_cached = cache.get("upgrade", upgrade_fp)
    if upgrade_cached is None:
        tasks.append(_upgrade_gate_task(image, upgrade_region, "player:upgrade"))
        tasks.extend(
            _upgrade_digit_tasks(image, upgrade_region, "player:upgrade_value")
        )

    refresh_region = regions["shop"]["refresh_button"]
    refresh_fp = cache.fingerprint(image, refresh_region)
    refresh_cached = cache.get("refresh", refresh_fp)
    if refresh_cached is None:
        tasks.append(
            _text_task(
                image,
                regions["shop"]["refresh_text"],
                "shop:refresh_text",
                psm=11,
                scale=4,
            )
        )
        tasks.extend(
            _refresh_count_tasks(image, refresh_region, "shop:refresh_count")
        )

    texts = ocr_tasks(tasks)

    # Resolve shop names, with a second pass only for hard name plates.
    unresolved_shop: dict[str, int] = {}
    for fingerprint, index in pending_shop.items():
        prefix = f"shop:{fingerprint}"
        keys = [f"{prefix}:tight", f"{prefix}:wide"]
        match, text = _pick_name_match(texts, keys, catalogs, shop_categories)
        if match is not None:
            shop_results[index] = (match, text)
            cache.put("shop", fingerprint, (match, text))
        else:
            unresolved_shop[fingerprint] = index

    if unresolved_shop:
        phase2: list[OcrTask] = []
        for fingerprint, index in unresolved_shop.items():
            phase2.extend(
                _shop_name_tasks(
                    image,
                    shop_slots[index]["name_region"],
                    f"shop:{fingerprint}:p2",
                    2,
                )
            )
        phase2_texts = ocr_tasks(phase2)
        for fingerprint, index in unresolved_shop.items():
            prefix = f"shop:{fingerprint}:p2"
            keys = [f"{prefix}:loose", f"{prefix}:cyan", f"{prefix}:sparse"]
            match, text = _pick_name_match(
                phase2_texts, keys, catalogs, shop_categories
            )
            if match is None:
                vision_match, vision_text = _vision_name_match(
                    image,
                    shop_slots[index]["name_region"],
                    catalogs,
                    shop_categories,
                )
                if vision_match is not None:
                    shop_results[index] = (vision_match, vision_text)
                    cache.put("shop", fingerprint, (vision_match, vision_text))
                    continue
                fallback = max(
                    (
                        texts.get(f"shop:{fingerprint}:tight", ""),
                        texts.get(f"shop:{fingerprint}:wide", ""),
                        phase2_texts.get(f"{prefix}:loose", ""),
                        phase2_texts.get(f"{prefix}:cyan", ""),
                        phase2_texts.get(f"{prefix}:sparse", ""),
                        vision_text,
                    ),
                    key=lambda value: len(clean_ocr_name(value)),
                )
                shop_results[index] = (None, fallback)
                cache.put("shop", fingerprint, (None, fallback))
            else:
                shop_results[index] = (match, text)
                cache.put("shop", fingerprint, (match, text))

    # Bench names: primary pass, then gray/otsu fallbacks for stragglers.
    unresolved_bench: dict[str, int] = {}
    for fingerprint, index in pending_bench.items():
        prefix = f"bench:{fingerprint}"
        match, text = _pick_name_match(
            texts, [f"{prefix}:loose"], catalogs, bench_categories
        )
        if match is not None:
            bench_results[index] = (match, text)
            cache.put("bench", fingerprint, (match, text))
        else:
            unresolved_bench[fingerprint] = index

    if unresolved_bench:
        fallback_tasks: list[OcrTask] = []
        for fingerprint, index in unresolved_bench.items():
            fallback_tasks.extend(
                _bench_name_tasks(
                    image,
                    bench_slots[index]["name_region"],
                    f"bench:{fingerprint}:p2",
                    2,
                )
            )
        fallback_texts = ocr_tasks(fallback_tasks)
        for fingerprint, index in unresolved_bench.items():
            prefix = f"bench:{fingerprint}:p2"
            match, text = _pick_name_match(
                fallback_texts,
                [f"{prefix}:gray", f"{prefix}:otsu"],
                catalogs,
                bench_categories,
            )
            if match is None:
                vision_match, vision_text = _vision_name_match(
                    image,
                    bench_slots[index]["name_region"],
                    catalogs,
                    bench_categories,
                )
                if vision_match is not None:
                    bench_results[index] = (vision_match, vision_text)
                    cache.put("bench", fingerprint, (vision_match, vision_text))
                    continue
                fallback = max(
                    (
                        texts.get(f"bench:{fingerprint}:loose", ""),
                        fallback_texts.get(f"{prefix}:gray", ""),
                        fallback_texts.get(f"{prefix}:otsu", ""),
                        vision_text,
                    ),
                    key=lambda value: len(clean_ocr_name(value)),
                )
                bench_results[index] = (None, fallback)
                cache.put("bench", fingerprint, (None, fallback))
            else:
                bench_results[index] = (match, text)
                cache.put("bench", fingerprint, (match, text))

    # Details/effects are a last resort for shop cards whose title failed.
    detail_jobs: list[tuple[int, str, list[OcrTask]]] = []
    for index, result in enumerate(shop_results):
        if result is not None and result[0] is not None:
            continue
        details = shop_slots[index].get("detail_regions") or []
        if not details:
            continue
        detail_tasks = [
            _text_task(
                image,
                detail_region,
                f"shopdetail:{index}:{position}:{psm}",
                psm=psm,
                scale=4,
            )
            for position, detail_region in enumerate(details)
            for psm in (6, 4)
        ]
        detail_jobs.append((index, shop_fps[index], detail_tasks))

    if detail_jobs:
        detail_texts = ocr_tasks([task for _, _, batch in detail_jobs for task in batch])
        for index, fingerprint, batch in detail_jobs:
            combined = "\n".join(detail_texts.get(task.key, "") for task in batch)
            match = resolve_card(combined, catalogs, shop_categories)
            if match is not None:
                shop_results[index] = (match, combined)
                cache.put("shop", fingerprint, (match, combined))

    # Prices: primary OCR already ran; retry nearby crops in parallel on failure.
    unresolved_prices: dict[str, int] = {}
    for fingerprint, index in pending_prices.items():
        price = _parse_price(texts.get(f"price:{fingerprint}", ""))
        if price != "未识别":
            price_results[index] = price
            cache.put("price", fingerprint, price)
        else:
            unresolved_prices[fingerprint] = index

    if unresolved_prices:
        nearby: list[OcrTask] = []
        offsets = [
            (dx, dy)
            for dx in (-0.005, 0, 0.005)
            for dy in (-0.005, 0, 0.005)
            if dx or dy
        ]
        for fingerprint, index in unresolved_prices.items():
            region = shop_slots[index]["price_region"]
            x, y, width, height = region["xywh"]
            for position, (dx, dy) in enumerate(offsets):
                nearby.append(
                    _price_task(
                        image,
                        {"xywh": [x + dx, y + dy, width, height]},
                        f"price:{fingerprint}:near:{position}",
                    )
                )
        nearby_texts = ocr_tasks(nearby)
        for fingerprint, index in unresolved_prices.items():
            candidates = [
                _parse_price(nearby_texts.get(task.key, ""))
                for task in nearby
                if task.key.startswith(f"price:{fingerprint}:near:")
            ]
            counts = {
                candidate: candidates.count(candidate)
                for candidate in candidates
                if candidate != "未识别"
            }
            price = "未识别"
            if counts:
                winner = max(counts, key=counts.get)
                if counts[winner] >= 4:
                    price = winner
            price_results[index] = price
            cache.put("price", fingerprint, price)

    # ---- Reporting -----------------------------------------------------
    print("商店：")
    for index, slot in enumerate(shop_slots, start=1):
        result = shop_results[index - 1]
        match, text = result if result is not None else (None, "")
        print_recognized_card(
            index,
            match,
            text,
            shop_price=price_results[index - 1] or "未识别",
        )
    identified = sum(
        1
        for result in shop_results
        if result is not None and result[0] is not None
    )
    state = "展开" if identified else "未知"

    if refresh_cached is not None:
        refresh_text, refresh_count = refresh_cached
    else:
        refresh_text = texts.get("shop:refresh_text", "")
        refresh_count = _first_digit(
            texts, "shop:refresh_count", (8, 7), maximum=99
        )
        if refresh_count == "未识别":
            refresh_count = ""
        cache.put("refresh", refresh_fp, (refresh_text, refresh_count))
    print(f"  状态{state}·刷新{refresh_cost(refresh_text, refresh_count)}")

    print("备战区：")
    for index, slot in enumerate(bench_slots, start=1):
        result = bench_results[index - 1]
        match, text = result if result is not None else (None, "")
        print_recognized_card(index, match, text)

    if health_cached is not None:
        health = health_cached
    else:
        health = _first_digit(texts, "player:health", (8, 7), maximum=200)
        cache.put("health", health_fp, health)

    if energy_cached is not None:
        energy = energy_cached
    else:
        energy = _first_digit(texts, "player:energy", (8, 7), maximum=999)
        cache.put("energy", energy_fp, energy)

    if upgrade_cached is not None:
        upgrade = upgrade_cached
    else:
        upgrade_text = normalize(texts.get("player:upgrade", ""))
        if "升级" in upgrade_text:
            upgrade_value = _first_digit(
                texts, "player:upgrade_value", (7, 8), maximum=99
            )
            upgrade = (
                f"升级{upgrade_value}能量"
                if upgrade_value != "未识别"
                else "升级未识别"
            )
        else:
            upgrade = "升级未开放"
        cache.put("upgrade", upgrade_fp, upgrade)
    print(f"玩家：血量{health}·能量{energy}·{upgrade}")

    elapsed = time.monotonic() - started
    log_timing(f"（识别耗时 {elapsed:.2f} 秒）")


def capture_screen(output: Path) -> Path:
    capture_after(output, 0.0)
    return output


CAPTURE_SOURCE = ROOT / "tools" / "capture.swift"
CAPTURE_BINARY = ROOT / ".cache" / "capture"
CAPTURE_OWNER = "王者万象棋"  # 2026-12-02：检测到实际窗口所有者为“王者万象棋”（ScreenCaptureKit 报告名）
# 旧值“腾讯应用宝-移动应用引擎”用于老版本应用宝宿主


def monotonic_shared() -> float:
    """与截图助手共用的时钟（``CLOCK_MONOTONIC``）。

    Python 的 ``time.monotonic()`` 在这台 Mac 上从进程启动算起，跨进程不能
    直接比较；助手也用 ``CLOCK_MONOTONIC``，两边才对得上。
    """
    try:
        return time.clock_gettime(time.CLOCK_MONOTONIC)
    except (AttributeError, OSError):  # 不是 macOS，或旧的 Python
        return time.monotonic()


def _capture_helper() -> Path | None:
    """Build tools/capture.swift on first use; None when it cannot be built."""
    if shutil.which("swiftc") is None:
        return None
    try:
        stale = (
            not CAPTURE_BINARY.exists()
            or CAPTURE_BINARY.stat().st_mtime < CAPTURE_SOURCE.stat().st_mtime
        )
        if stale:
            CAPTURE_BINARY.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["swiftc", "-O", str(CAPTURE_SOURCE), "-o", str(CAPTURE_BINARY)],
                check=True,
                capture_output=True,
                timeout=300,
            )
    except (OSError, subprocess.SubprocessError):
        return None
    return CAPTURE_BINARY if CAPTURE_BINARY.exists() else None


class CaptureNotFrontmost(RuntimeError):
    """助手在，但游戏窗口不在最前面（可能压着系统弹窗）：这一帧要截整屏。"""


class CapturePending(RuntimeError):
    """A non-blocking raw screenshot poll did not find a newer frame."""


class _CaptureServer:
    """A long-running ``capture <owner>`` helper feeding a ScreenCaptureKit stream.

    ``screencapture`` costs 0.3–1.3 s per call here, and that delay lands
    between every two actions.  The helper keeps the newest stream frame in
    memory, so a shot is just an encode; asking for a frame captured no earlier
    than a given time also replaces the "sleep after the click, then capture"
    wait — both happen at once.

    The helper answers one line per request: ``ok <capture time> <age ms>`` or
    ``err <reason>``.
    """

    def __init__(self, helper: Path, owner: str, *, strict_window: bool = False) -> None:
        self.process = subprocess.Popen(
            [str(helper), owner, *(["--strict-window"] if strict_window else [])],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self.lines: "queue.Queue[str | None]" = queue.Queue()
        threading.Thread(target=self._drain, daemon=True).start()
        try:
            ready = self._read(timeout=10.0)
        except TimeoutError:
            self.close()
            raise
        if ready is None or not ready.startswith("ready"):
            self.close()
            raise OSError(ready or "capture helper did not start")
        fields = ready.split("\t")
        self.window_geometry = None
        if len(fields) == 8:
            try:
                self.window_geometry = (tuple(float(v) for v in fields[3:7]), float(fields[7]))
            except ValueError:
                pass
        if strict_window and self.window_geometry is None:
            self.close()
            raise OSError("Mac 截图助手没有返回实际窗口几何")

    def _drain(self) -> None:
        assert self.process.stdout is not None
        for line in self.process.stdout:
            self.lines.put(line.rstrip("\n"))
        self.lines.put(None)

    def _read(self, timeout: float) -> str | None:
        try:
            return self.lines.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError("capture helper timed out")

    def shot(
        self,
        path: Path,
        after: float,
        timeout: float = 8.0,
        crop: tuple[int, int, int, int] | None = None,
        wait_change: bool = False,
        after_max: float | None = None,
        raw: bool = False,
    ) -> float:
        """Ask for a frame; ``crop`` is (left, top, width, height) in screen pixels.

        ``wait_change`` 用 ``shotc``：截**动作效果已经渲染出来**的第一帧
        （画面和请求到达时那一幕不一样），``after_max`` 没变化时兜底。
        """
        assert self.process.stdin is not None
        if wait_change:
            line = (
                f"shotc\t{path}\t{after:.6f}"
                f"\t{(after_max if after_max is not None else after):.6f}"
            )
        else:
            command = "shotraw" if raw else "shot"
            line = f"{command}\t{path}\t{after:.6f}"
        if crop is not None:
            line += "\t" + "\t".join(f"{value:.0f}" for value in crop)
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()
        line = self._read(timeout=timeout)
        if line is None:
            raise OSError("capture helper exited")
        if raw and line == "pending":
            raise CapturePending("Mac 截图尚未换帧")
        if not line.startswith("ok\t"):
            if "frontmost" in line:
                raise CaptureNotFrontmost(line)
            raise OSError(line)
        return float(line.split("\t")[1])

    def close(self) -> None:
        try:
            if self.process.stdin is not None:
                self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.process.kill()


_CAPTURE_SERVER: _CaptureServer | None = None
_CAPTURE_FAILED = False


def _capture_server() -> _CaptureServer | None:
    global _CAPTURE_SERVER, _CAPTURE_FAILED
    if _CAPTURE_SERVER is not None and _CAPTURE_SERVER.process.poll() is None:
        return _CAPTURE_SERVER
    if _CAPTURE_SERVER is not None:
        _CAPTURE_SERVER.close()
        _CAPTURE_SERVER = None
    if _CAPTURE_FAILED:
        return None
    helper = _capture_helper()
    if helper is None:
        _CAPTURE_FAILED = True
        return None
    try:
        _CAPTURE_SERVER = _CaptureServer(helper, CAPTURE_OWNER)
    except (OSError, TimeoutError):
        _CAPTURE_FAILED = True
        return None
    return _CAPTURE_SERVER


def _drop_capture_server() -> None:
    global _CAPTURE_SERVER
    if _CAPTURE_SERVER is not None:
        _CAPTURE_SERVER.close()
        _CAPTURE_SERVER = None


def stop_capture_server() -> None:
    """Shut the helper down (tests, or before rebuilding it)."""
    global _CAPTURE_FAILED
    _drop_capture_server()
    _CAPTURE_FAILED = False


# 常驻助手按行响应且没有请求 ID。验证超时后，后台截图可能尚未结束，
# 主循环必须等该响应被取走，避免把上一张图的回复当成本帧结果。
_CAPTURE_LOCK = threading.Lock()


def _capture_into(
    output: Path,
    after: float,
    crop: tuple[int, int, int, int] | None = None,
    wait_change: bool = False,
    after_max: float | None = None,
) -> tuple[float, bool]:
    with _CAPTURE_LOCK:
        return _capture_serial(output, after, crop, wait_change, after_max)


def _capture_serial(
    output: Path,
    after: float,
    crop: tuple[int, int, int, int] | None = None,
    wait_change: bool = False,
    after_max: float | None = None,
) -> tuple[float, bool]:
    """Capture into ``output``; return (shot time, whether it came pre-cropped)."""
    output.parent.mkdir(parents=True, exist_ok=True)
    server = _capture_server()
    if server is not None:
        try:
            return (
                server.shot(
                    output,
                    after,
                    crop=crop,
                    wait_change=wait_change,
                    after_max=after_max,
                ),
                crop is not None,
            )
        except CaptureNotFrontmost:
            # 游戏不在最前面：截整屏才能看到压在上面的那个弹窗，别动助手。
            return _screencapture(output, after_max if wait_change else after), False
        except (OSError, ValueError, TimeoutError):
            # 助手挂了（窗口重开、权限被收回）：丢掉，这一次退回 screencapture，
            # 下一帧会重新启动一个。
            _drop_capture_server()
    return _screencapture(output, after_max if wait_change else after), False


def capture_after(output: Path, after: float) -> float:
    """截图到 ``output``，返回这张画面在共用时钟上的拍摄时刻。

    ``after`` 是共用时钟（``monotonic_shared``）的时刻：返回的图不会早于它。
    截图助手在线时它直接等到这一帧再编码；助手不可用时退回
    ``screencapture``——先睡到 ``after`` 再截。
    """
    return _capture_into(output, after)[0]


def capture_view(
    output: Path,
    after: float,
    box: tuple[int, int, int, int],
    wait_change: bool = False,
    after_max: float | None = None,
) -> tuple[float, bool]:
    """只截游戏画面那一块（``box`` 是整屏像素 (left, top, right, bottom)）。

    返回 (拍摄时刻, 文件是否已经是裁好的游戏画面)。截图助手直接把窗口画面
    里这一块编码出来，Python 不用再解一张 2940×1912 的整屏 png；助手续不上
    （游戏被挡住、助手挂了）时退回 ``screencapture`` 整屏截图，返回 False，
    调用方自己裁。``wait_change`` 见 _CaptureServer.shot。
    """
    crop = (box[0], box[1], box[2] - box[0], box[3] - box[1])
    return _capture_into(
        output, after, crop, wait_change=wait_change, after_max=after_max
    )


def _screencapture(output: Path, after: float) -> float:
    if shutil.which("screencapture") is None:
        raise RuntimeError("未找到 macOS screencapture 命令；请在 macOS 上运行实时截图。")
    result = subprocess.run(
        ["screencapture", "-x", "-m", str(output)],
        capture_output=True,
        check=False,
    )
    detail = result.stderr.decode("utf-8", errors="replace").strip()
    if "could not create image from display" in detail:
        # 另一路截图（常驻助手/系统截图）正占着屏幕时会这样报，隔一下再来一次
        # 就好；权限被收回时两次都会失败，照常抛错。
        result = subprocess.run(
            ["screencapture", "-x", "-m", str(output)],
            capture_output=True,
            check=False,
        )
        detail = result.stderr.decode("utf-8", errors="replace").strip()
    if result.returncode != 0 or not output.is_file():
        raise RuntimeError(
            "截图失败。请确认已授予终端/VS Code“屏幕录制”权限。"
            + (f" 系统信息：{detail}" if detail else "")
        )
    return monotonic_shared()


def crop_viewport(image: Image.Image, viewport: str | None) -> Image.Image:
    if viewport is None:
        return image
    try:
        values = [float(value.strip()) for value in viewport.split(",")]
    except ValueError as exc:
        raise ValueError("--viewport 格式应为 x,y,width,height 四个比例数值。") from exc
    if (
        len(values) != 4
        or any(not 0 <= value <= 1 for value in values)
        or values[2] <= 0
        or values[3] <= 0
        or values[0] + values[2] > 1
        or values[1] + values[3] > 1
    ):
        raise ValueError("--viewport 必须是画面内的有效比例 x,y,width,height。")
    x, y, width, height = values
    image_width, image_height = image.size
    return image.crop(
        (
            round(x * image_width),
            round(y * image_height),
            round((x + width) * image_width),
            round((y + height) * image_height),
        )
    )


def print_calibration(coordinates_path: Path) -> None:
    try:
        config = json.loads(coordinates_path.read_text(encoding="utf-8"))
        reference = config["reference_size"]
        width, height = int(reference["width"]), int(reference["height"])
        regions = config["regions"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise RuntimeError(f"无法读取坐标配置 {coordinates_path}: {exc}") from exc

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            if "xywh" in value:
                x, y, box_width, box_height = value["xywh"]
                left = round(x * width)
                top = round(y * height)
                right = round((x + box_width) * width)
                bottom = round((y + box_height) * height)
                print(
                    f"{value.get('name', '未命名')}: "
                    f"({left}, {top})–({right}, {bottom}) px"
                )
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    print(f"坐标配置：{coordinates_path}（基准 {width}×{height}）")
    visit(regions)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="截图并识别王者万象棋商店、备战区和玩家状态。"
    )
    parser.add_argument(
        "--screenshot",
        type=Path,
        help="识别已有截图（指定后只处理一次，不访问桌面）。",
    )
    parser.add_argument(
        "--viewport",
        help="可选游戏画面裁切比例：x,y,width,height；适用于含桌面/模拟器边框的截图。",
    )
    parser.add_argument(
        "--coordinates",
        type=Path,
        default=ROOT / "config" / "coordinates.json",
        help="UI 归一化坐标配置文件。",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "captures" / "latest.png",
        help="实时截图保存位置（默认 captures/latest.png）。",
    )
    parser.add_argument("--once", action="store_true", help="截图识别一次后退出。")
    parser.add_argument(
        "--show-coordinates",
        action="store_true",
        help="列出坐标配置按基准分辨率换算后的像素范围。",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=5.0,
        help="连续识别的间隔秒数（默认 5 秒，最小 1 秒）。",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="禁用跨帧缓存；每帧都重新识别所有卡牌。",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.interval < 1:
        print("--interval 不能小于 1 秒。", file=sys.stderr)
        return 2
    if args.show_coordinates:
        try:
            print_calibration(args.coordinates)
            return 0
        except RuntimeError as exc:
            print(f"错误：{exc}", file=sys.stderr)
            return 1
    if shutil.which("tesseract") is None:
        print("未找到 tesseract，请安装 Tesseract OCR 并添加到 PATH。", file=sys.stderr)
        return 1
    try:
        catalogs = load_catalogs()
        if args.screenshot:
            describe_screen(
                args.screenshot,
                args.coordinates,
                catalogs,
                viewport=args.viewport,
            )
            return 0
        cache = None if args.no_cache else RecognitionCache()
        while True:
            scan_started = time.monotonic()
            screenshot = capture_screen(args.output)
            describe_screen(
                screenshot,
                args.coordinates,
                catalogs,
                viewport=args.viewport,
                cache=cache,
            )
            if args.once:
                return 0
    except KeyboardInterrupt:
        print("\n已停止识别。")
        return 0
    except (OSError, RuntimeError, KeyError, ValueError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


# OCR 和屏幕解析的分段计时；批次、Tesseract 单任务和整屏解析分别可见。
for _timed_name, _timed_label in {
    "_run_tesseract": "Tesseract单任务",
    "ocr_tasks": "OCR任务批次",
    "recognize_shop_names": "商店卡名识别",
    "read_shop_price": "商店价格识别",
    "read_player_number": "玩家数字识别",
    "read_upgrade_pill": "升级按钮识别",
    "describe_screen": "整屏文字识别与卡牌匹配",
}.items():
    if callable(globals().get(_timed_name)):
        _threshold = 0.0 if _timed_name in {"_run_tesseract", "ocr_tasks"} else 0.02
        globals()[_timed_name] = timed(_timed_label, threshold=_threshold)(
            globals()[_timed_name]
        )


if __name__ == "__main__":
    raise SystemExit(main())
