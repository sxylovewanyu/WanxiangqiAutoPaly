"""商店牌面按“图鉴”里的主卡图拟合，认出每张牌是什么。

店名牌的 OCR 每帧要先读整条名称行、再按牌位逐格补读，刷新商店时这一段是
最慢的；主卡图拟合只看牌面中间的卡图窗口，把窗口缩到 64×46 固定尺寸后，
一次矩阵乘就能把英雄/效果牌/装备牌的主卡图全比一遍，一帧四张牌几毫秒出结果。

拟合用余弦相似度：主卡图和牌面窗口各自减去均值后归一化，取最像的一张。
三种牌一起拟合，是因为“1阶英雄兑换券”这类效果牌的卡面就是一张英雄立绘，
只比英雄主卡图会把它当成某位英雄；带上效果牌自己的主卡图，它就会输给自己
那张券。实测四张真牌的正确卡得分 0.53～0.73，效果牌/装备牌互相之间、以及
牌位上认不出内容时最高只到 0.42 上下。

装备图标（备战席的装备牌、拖到英雄后弹出的成装四选一）另走一条路：这些
界面里显示的是方形的装备图标，用装备合成场景的缩略图（裁掉四周边框）
做 ``cv2.matchTemplate``，正确图标 0.87～0.97，背景/别的牌一般不超过 0.57。
主卡图在这些位置只有 0.36 左右，不能用。
"""

from __future__ import annotations

import functools
import json
from collections import OrderedDict
from pathlib import Path
from wanxiangqi.paths import ROOT as PROJECT_ROOT
from typing import Any, Iterable

import cv2
import numpy as np
from PIL import Image

ATLAS_DIR = PROJECT_ROOT / "图鉴"
TEMPLATE_DIR = ATLAS_DIR / "识别模板"
# (牌的种类, 图鉴里的子目录)。英雄排在前面：万一两类模板得分打平，
# 先按英雄算（商店买英雄才是主线）。
ATLAS_SETS = (("英雄", "英雄牌"), ("效果牌", "效果牌"), ("装备牌", "装备牌"))
# 主卡图是 404×564 的整张卡面：上面这段才是卡图，再往下是名称行、说明和
# 阵营条。拟合只比卡图，免得名称文字的颜色随卡而变。
ART_ROWS = 320
# 商店牌位里的卡图窗口，按牌位自身宽高的比例给（dx, dy, dw, dh）：上边让开
# 卡片边框，下边在名称行之前收住，右边把能量价徽记留在窗口里（每张牌都
# 有，不影响区分，但窗口再宽就会带进相邻牌）。
ART_WINDOW = (0.030, 0.009, 0.945, 0.539)
# 备战席卡牌比商店牌矮：整张卡只有“卡图 + 名称行”，卡图一直占到名称行
# 上方（实测 y≈0.807~0.925，占卡高 0.787），不像商店卡下面还有一大块说明。
BENCH_ART_WINDOW = (0.030, 0.009, 0.945, 0.787)
# 拟合尺寸（宽×高）：牌图窗口是横向构图（约 1.4:1），缩到这个尺寸还看得出
# 构图和配色，再大只是更慢。
MATCH_SIZE = (64, 46)
# 牌面窗口和主卡图的构图差一两像素：三个方向的微移各试一遍。
SHIFTS = (-1, 0, 1)
# 余弦相似度门限。真牌实测 0.53～0.73，但压暗/半透明的帧上会掉到 0.45；
# 认不出内容、或者把一种牌错认成另一种时，最高一般不超过 0.42。
MIN_SCORE = 0.44
# 英雄牌要和“其他牌”拉开这么多分才算英雄。商店里的“1阶英雄兑换券”这类
# 效果牌，卡面本身就是一张英雄立绘；换牌动画里卡片缩小、鼠标悬浮时卡面
# 发蓝光，都会让英雄牌和效果牌的分咬得很紧。真英雄实测领先 0.07 以上，
# 咬得近的宁可记“未识别”，也不能把效果牌当英雄买掉。
HERO_MARGIN = 0.05
# 一帧商店里至少三张牌低于这个分数，也按“没看清”处理：换牌动画、开门动画
# 或压暗的帧上，四张牌会整体掉分，这时任何买牌/刷新决定都不可靠。
WEAK_SCORE = 0.5
# 一帧里连“是哪张牌”都认不出（match_name 为空）的牌位达到这个数，整帧作废。
# 只差一张时仍然可用：那一格不给英雄名、买牌不点它，其余三张照常分析，
# 免得图鉴里少一张新牌就让整局卡住不动。
UNRECOGNIZED_LIMIT = 2
# 判断“刷新后牌面换没换”的指纹尺寸。
SIGNATURE_SIZE = (32, 24)

# 装备图标（备战席牌面、成装四选一）按 ``图鉴/装备牌/*_缩略图`` 拟合。
# 主卡图是整张竖版卡面（图上还有名称行和卡框），和游戏里的圆形装备图标构图
# 对不上，实测最高只到 0.36；缩略图是方形的图标本身，裁掉四周一圈边框后
# 拟合同样的图标能到 0.90 以上。
ICON_DIR = ATLAS_DIR / "装备牌"
ICON_CROP = 0.15
# 正确图标的得分实测 0.87～0.96（成装扇形）、0.91～0.93（备战席），
# 认错/背景最高约 0.56，门限和领先分留出余量。
ICON_MIN_SCORE = 0.62
ICON_MARGIN = 0.06

# 场上英雄血条下方那一排“已穿戴装备”的小图标：图标直径约 0.010～0.012
# 倍画面宽，位置在血条往下 0.04、往上 0.012 的一条窄带里。图标外面有深色
# 圆环，先用 Hough 找圆环再在圆环范围内匹配：整条扫描会把英雄身体和地面
# 纹理当成图标（实测误报能到 0.95），只保留圆环里的峰值就干净了。
BOARD_ICON_SIZES = (0.009, 0.0105, 0.012, 0.0135)
BOARD_ICON_THRESHOLD = 0.78
BOARD_ICON_MARGIN = 0.04
BOARD_ICON_HALF_WIDTH = 0.045
BOARD_ICON_UP = 0.040
BOARD_ICON_DOWN = 0.012


def _window(
    slot: dict[str, Any], window: tuple[float, float, float, float] = ART_WINDOW
) -> tuple[float, float, float, float]:
    x, y, width, height = slot["xywh"]
    dx, dy, dw, dh = window
    return (x + dx * width, y + dy * height, dw * width, dh * height)


def card_art(
    image: Image.Image,
    slot: dict[str, Any],
    window: tuple[float, float, float, float] = ART_WINDOW,
) -> Image.Image:
    """牌位上卡图窗口的截图（像素坐标）。"""
    x, y, width, height = _window(slot, window)
    left = round(x * image.width)
    top = round(y * image.height)
    right = round((x + width) * image.width)
    bottom = round((y + height) * image.height)
    return image.crop((left, top, max(left + 1, right), max(top + 1, bottom)))


@functools.lru_cache(maxsize=1)
def _template_index() -> dict[str, Any]:
    with (TEMPLATE_DIR / "manifest.json").open(encoding="utf-8") as file:
        manifest = json.load(file)
    if manifest["schema_version"] != 2:
        raise ValueError("图鉴识别模板需要 v2 索引")
    return manifest


def _template_images(scene: str, kind: str, category: str):
    manifest = _template_index()
    for template_id in manifest["scenes"][scene]:
        template = manifest["templates"][template_id]
        if template["kind"] == kind and template["category"] == category:
            yield template["name"], TEMPLATE_DIR / manifest["assets"][template["asset"]]["path"]


@functools.lru_cache(maxsize=8)
def _atlas(
    root: str = str(ATLAS_DIR),
    include_talent: bool = False,
    bench_only: bool = False,
) -> tuple[tuple[tuple[str, str], ...], np.ndarray]:
    """((种类, 牌名), 归一化后的主卡图向量矩阵)，只读一次。

    ``include_talent=True`` 时把 ``图鉴/天赋牌`` 也纳入拟合——备战席上的
    “镜像迷离”是天赋牌，商店/拍卖不需要它。
    """
    entries: list[tuple[str, str]] = []
    rows: list[np.ndarray] = []
    atlas_sets = ATLAS_SETS + ((("天赋牌", "天赋牌"),) if include_talent else ())
    for kind, folder in atlas_sets:
        if Path(root) == ATLAS_DIR:
            if bench_only:
                images = _template_images("备战席位", "Benth", folder)
            else:
                scene = "天赋" if folder == "天赋牌" else "商店"
                images = _template_images(scene, "主卡", folder)
        else:
            images = ((path.stem.split("_")[1], path)
                      for path in sorted((Path(root) / folder).glob("*_主卡图.*")))
        for name, path in images:
            with Image.open(path) as image:
                art = image.convert("RGB")
            art = art.crop((0, 0, art.width, min(ART_ROWS, art.height)))
            art = art.resize(MATCH_SIZE)
            vector = np.asarray(art, dtype=np.float32).ravel()
            vector -= vector.mean()
            rows.append(vector)
            entries.append((kind, name))
    matrix = np.stack(rows)
    matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-6)
    return tuple(entries), matrix


# 英雄的黄金/觉醒版卡面（AWAKENING）与主卡图不是一张图。单独做一个小图鉴，
# 只有它明显比主卡图更像当前卡面时才采用；直接混进主图鉴会把普通店牌抢掉
# （实测金色裴擒虎被认成姬小满，普通狂铁被认成刘禅）。
AWAKENED_MIN_SCORE = 0.62
AWAKENED_MARGIN = 0.06


@functools.lru_cache(maxsize=2)
def _awakened_atlas(
    root: str = str(ATLAS_DIR),
) -> tuple[tuple[tuple[str, str], ...], np.ndarray]:
    """英雄觉醒卡（金色）的主卡图向量；没有文件时返回空矩阵。"""
    entries: list[tuple[str, str]] = []
    rows: list[np.ndarray] = []
    if Path(root) == ATLAS_DIR:
        images = _template_images("备战席位", "觉醒卡上2-3", "英雄牌")
    else:
        images = ((path.stem.split("_")[1], path)
                  for path in sorted((Path(root) / "英雄牌").glob("*_觉醒卡.*")))
    for name, path in images:
        with Image.open(path) as image:
            art = image.convert("RGB")
        art = art.crop((0, 0, art.width, min(ART_ROWS, art.height)))
        art = art.resize(MATCH_SIZE)
        vector = np.asarray(art, dtype=np.float32).ravel()
        vector -= vector.mean()
        rows.append(vector)
        entries.append(("英雄", name))
    if not rows:
        return tuple(entries), np.zeros((0, 1), dtype=np.float32)
    matrix = np.stack(rows)
    matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-6)
    return tuple(entries), matrix


def _variants(small: np.ndarray) -> Iterable[np.ndarray]:
    """把缩小的牌图窗口平移 ±1 像素各取一遍（边缘复制，不环绕）。"""
    height, width = small.shape[:2]
    padded = np.pad(small, ((1, 1), (1, 1), (0, 0)), mode="edge")
    for dy in SHIFTS:
        for dx in SHIFTS:
            yield padded[1 + dy : 1 + dy + height, 1 + dx : 1 + dx + width, :]


def _best_scores(small: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """牌面窗口（含 ±1 像素平移）对每个模板的最高分。"""
    best = np.full(len(matrix), -1.0, dtype=np.float32)
    if len(matrix) == 0:
        return best
    for variant in _variants(small):
        vector = variant.ravel() - variant.mean()
        norm = float(np.linalg.norm(vector))
        if norm < 1e-6:
            continue
        # macOS 的 Accelerate BLAS 偶尔会对完全正常的 matmul 报 “divide by
        # zero”；数值本身是有限的（矩阵和向量都已归一化），把这类 FP 警告关掉。
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            scores = matrix @ (vector / norm)
        best = np.maximum(best, scores)
    return best


def match_art(
    image: Image.Image,
    *,
    min_score: float = MIN_SCORE,
    include_talent: bool = False,
    include_awakened: bool = True,
    bench_only: bool = False,
) -> dict[str, Any]:
    """最像的那张牌。

    返回 ``kind``/``name``/``score``（低于 ``min_score`` 时 name 为 None）和
    第二像的 ``runner_kind``/``runner_name``/``runner_score``。
    ``include_talent=True`` 时备战席的“镜像迷离”等天赋牌也参与拟合。
    ``include_awakened`` 打开时，金色觉醒卡只有在明显更准时才替换主卡图结果。
    """
    entries, matrix = _atlas(include_talent=include_talent, bench_only=bench_only)
    small = np.asarray(image.convert("RGB").resize(MATCH_SIZE), dtype=np.float32)
    best = _best_scores(small, matrix)
    if include_awakened:
        awakened_entries, awakened_matrix = _awakened_atlas()
        if len(awakened_entries):
            awakened_best = _best_scores(small, awakened_matrix)
            awakened_top = int(awakened_best.argmax())
            if (
                float(awakened_best[awakened_top]) >= AWAKENED_MIN_SCORE
                and float(awakened_best[awakened_top])
                > float(best.max()) + AWAKENED_MARGIN
            ):
                entries = entries + awakened_entries
                best = np.concatenate([best, awakened_best])
    order = np.argsort(best)[::-1]
    top = int(order[0])
    second = int(order[1]) if len(order) > 1 else top
    kind, name = entries[top]
    # 英雄牌单独和“其他牌（效果牌/装备牌）”的最高分比一比：商店能卖效果牌，
    # 而效果牌的卡面常常就是英雄立绘（英雄兑换券），换牌动画/悬浮高亮时
    # 分数又咬得紧，别让这类牌冒充英雄被买走。
    hero_scores = [
        float(best[index])
        for index, (entry_kind, _entry_name) in enumerate(entries)
        if entry_kind == "英雄"
    ]
    other_scores = [
        float(best[index])
        for index, (entry_kind, _entry_name) in enumerate(entries)
        if entry_kind != "英雄"
    ]
    hero_score = max(hero_scores, default=-1.0)
    other_score = max(other_scores, default=-1.0)
    confident = float(best[top]) >= min_score
    hero_clear = (
        kind == "英雄"
        and confident
        and hero_score - other_score >= HERO_MARGIN
    )
    return {
        "kind": kind,
        # 拟合出来的那张牌的名字（效果牌/装备牌也会给），日志里用。
        "match_name": name if confident else None,
        # 只有“确实是英雄、而且明显比任何效果牌/装备牌更像”时才给英雄名。
        # 商店买牌只看这个字段，所以咬得近的牌在这里就变成“未识别”。
        "name": name if hero_clear else None,
        "score": float(best[top]),
        "hero_score": hero_score,
        "other_score": other_score,
        "runner_kind": entries[second][0],
        "runner_name": entries[second][1],
        "runner_score": float(best[second]),
        # 前几名候选：备战席卡图小、压暗时最高分可能不高，但正确牌通常还在
        # 前几名里；文字识别读到名字后，只要名字在这个候选表里就按可靠处理。
        "candidates": [
            (entries[int(index)][0], entries[int(index)][1], float(best[index]))
            for index in order[:6]
        ],
    }


def image_key(crop: Image.Image) -> tuple:
    """裁剪块的 (尺寸, 像素哈希)：同像素给同一个键，读数缓存用。"""
    return (crop.size, hash(crop.tobytes()))


def shop_heroes(
    image: Image.Image, slots: list[dict[str, Any]], *, min_score: float = MIN_SCORE
) -> list[dict[str, Any]]:
    """每个商店牌位一个结果。

    ``slot`` 从 1 开始；``name`` 只在认出是英雄时给名字（效果牌、装备牌、
    认不出的牌都是 None）；``x`` 是点击用的牌面中心。``kind`` 是拟合出来的
    牌种类，日志里看得出这张位卖的是效果牌还是装备牌。
    """
    results: list[dict[str, Any]] = []
    for index, slot in enumerate(slots, start=1):
        match = match_art(card_art(image, slot), min_score=min_score)
        x, _y, width, _height = slot["xywh"]
        results.append(
            {
                "slot": index,
                "kind": match["kind"],
                # 拟合出来的那张牌的名字（效果牌/装备牌也会给），日志里用；
                # `name` 只在认出英雄时才有值（买牌只看它）。
                "match_name": match["match_name"],
                "name": match["name"],
                "score": match["score"],
                "hero_score": match["hero_score"],
                "other_score": match["other_score"],
                "runner_kind": match["runner_kind"],
                "runner_name": match["runner_name"],
                "runner_score": match["runner_score"],
                "x": x + width / 2,
                "bbox": tuple(slot["xywh"]),
            }
        )
    return results


def shop_reading_reliable(
    heroes: list[dict[str, Any]], *, weak_score: float = WEAK_SCORE
) -> bool:
    """这一帧的商店读数能不能拿来做决定。

    至少 ``UNRECOGNIZED_LIMIT`` 个牌位连“是哪张牌”都认不出（``match_name``
    为空），或者至少三张牌低于 ``weak_score``，就算没看清：认不出的可能正是
    必拿英雄，刷新会把它刷掉、买牌也可能点错格。调用方应当整帧作废、不发
    任何鼠标事件，重新截图再看。

    只认不出一个牌位时仍然可用：那一格不会给出英雄名，买牌不会点它，其余
    三张照常分析，免得图鉴里少一张新牌就让整局卡住不动。
    """
    if not heroes:
        return False
    unrecognized = sum(hero.get("match_name") is None for hero in heroes)
    if unrecognized >= UNRECOGNIZED_LIMIT:
        return False
    return sum(float(hero.get("score") or 0.0) < weak_score for hero in heroes) < 3


def row_signature(image: Image.Image, slots: list[dict[str, Any]]) -> np.ndarray | None:
    """四张牌的卡图指纹（uint8）：刷新后比较“牌换了没有”。"""
    thumbs = []
    for slot in slots:
        art = card_art(image, slot).convert("RGB").resize(SIGNATURE_SIZE)
        thumbs.append(np.asarray(art, dtype=np.uint8))
    if not thumbs:
        return None
    return np.stack(thumbs)


def signature_distance(first: np.ndarray | None, second: np.ndarray | None) -> float:
    """两张指纹的平均像素差（0～255）。缺一张时按“完全不一样”处理。"""
    if first is None or second is None:
        return 255.0
    if first.shape != second.shape:
        return 255.0
    return float(np.abs(first.astype(np.int16) - second.astype(np.int16)).mean())


@functools.lru_cache(maxsize=4)
def _equipment_icons(
    root: str = str(ICON_DIR),
) -> tuple[tuple[str, np.ndarray], ...]:
    """加载并裁掉装备合成缩略图的四周边框。"""
    icons: list[tuple[str, np.ndarray]] = []
    if Path(root) == ICON_DIR:
        images = _template_images("装备合成", "缩略图", "装备牌")
    else:
        images = ((path.stem.split("_")[1], path)
                  for path in sorted(Path(root).glob("*_缩略图.*")))
    for name, path in images:
        try:
            with Image.open(path) as source:
                image = source.convert("RGB")
        except OSError:
            continue
        width, height = image.size
        image = image.crop(
            (
                round(width * ICON_CROP),
                round(height * ICON_CROP),
                round(width * (1 - ICON_CROP)),
                round(height * (1 - ICON_CROP)),
            )
        )
        icons.append((name, np.asarray(image, dtype=np.uint8)))
    return tuple(icons)


def clear_caches(*, keep_reference_templates: bool = False) -> None:
    """Clear derived per-match caches, optionally preserving immutable banks."""
    if not keep_reference_templates:
        _atlas.cache_clear()
        _equipment_icons.cache_clear()
    _ICON_TEMPLATES.clear()


def half_frame(view: Image.Image, half: int = 2) -> np.ndarray:
    """整帧按 ``1/half`` 缩小的 RGB 矩阵：多个匹配窗口共用一次转换。

    match_equipment_icon 每个扇形窗口都要一次“整帧转矩阵+缩小”（实测
    0.2 秒级，四个窗口就是四次，2026-11-29 时延分析的 B7），调用方先转
    一次传进来。
    """
    frame = np.asarray(view.convert("RGB"), dtype=np.uint8)
    width, height = view.size
    return cv2.resize(
        frame,
        (max(1, width // half), max(1, height // half)),
        interpolation=cv2.INTER_AREA,
    )


_ICON_TEMPLATES: "dict[tuple[str, int], np.ndarray]" = {}


def match_equipment_icon(
    view: Image.Image,
    box: tuple[float, float, float, float],
    *,
    sizes: Iterable[float],
    half: int = 2,
    threshold: float = ICON_MIN_SCORE,
    margin: float = ICON_MARGIN,
    small: np.ndarray | None = None,
) -> dict[str, Any] | None:
    """在 ``box``（游戏画面像素框）里找一件装备图标。

    ``sizes`` 是图标边长占画面宽度的比例（同一件装备在不同界面里大小不同）。
    先按 ``1/half`` 缩小整帧再匹配，速度快四倍，精度足够。返回最像的
    ``name`` / ``score`` / ``runner_score`` / ``point``（归一化坐标，点图标
    中心）；没有足够可信的图标时返回 ``None``。

    门限之外还要求领先第二名 ``margin``：棋盘/卡面/说明文字上也能蹭到
    0.5 左右的分数，只靠门限会点错。``small`` 是 half_frame 的现成结果
    （多窗共用一次转换）。
    """
    width, height = view.size
    left = max(0, int(round(box[0])))
    top = max(0, int(round(box[1])))
    right = min(width, int(round(box[2])))
    bottom = min(height, int(round(box[3])))
    if right - left < 8 or bottom - top < 8:
        return None

    if small is None:
        small = half_frame(view, half)
    window = small[
        top // half : max(top // half + 1, bottom // half),
        left // half : max(left // half + 1, right // half),
    ]
    if window.shape[0] < 8 or window.shape[1] < 8:
        return None

    best: dict[str, tuple[float, float, float, int]] = {}
    for name, icon in _equipment_icons():
        for size in sizes:
            side = max(8, int(round(size * width / half)))
            if side > window.shape[0] or side > window.shape[1]:
                continue
            # 同一尺寸的模板每个扇形窗口都要用一次，缓存住（B7）。
            template = _ICON_TEMPLATES.get((name, side))
            if template is None:
                template = cv2.resize(
                    icon, (side, side), interpolation=cv2.INTER_AREA
                )
                _ICON_TEMPLATES[(name, side)] = template
            response = cv2.matchTemplate(window, template, cv2.TM_CCOEFF_NORMED)
            _minimum, peak, _min_location, location = cv2.minMaxLoc(response)
            peak = float(peak)
            if peak > best.get(name, (-1.0, 0.0, 0.0))[0]:
                best[name] = (
                    peak,
                    (left + (location[0] + side / 2) * half) / width,
                    (top + (location[1] + side / 2) * half) / height,
                    side * half,
                )
    if not best:
        return None
    ranked = sorted(best.items(), key=lambda pair: pair[1][0], reverse=True)
    name, (score, x, y, side) = ranked[0]
    runner = max(
        (value[0] for other, value in best.items() if other != name), default=-1.0
    )
    if score < threshold or score - runner < margin:
        return None
    return {
        "name": name,
        "score": score,
        "runner_score": runner,
        "point": (x, y),
        "bbox_xyxy_normalized": (max(0,x-side/(2*width)),max(0,y-side/(2*height)),
                                 min(1,x+side/(2*width)),min(1,y+side/(2*height))),
    }


def find_board_equipment(
    view: Image.Image,
    point: tuple[float, float],
    *,
    sizes: Iterable[float] = BOARD_ICON_SIZES,
    threshold: float = BOARD_ICON_THRESHOLD,
    margin: float = BOARD_ICON_MARGIN,
) -> list[dict[str, Any]]:
    """场上英雄血条下方“已穿戴装备”的小图标（从左到右）。

    ``point`` 是 ``board_heroes`` 给出的血条落点（血条中心往下 0.04）。装备
    图标就在血条下面一条很窄的横带里：先在这一带里找深色圆环（Hough），
    再只在圆环范围里跑缩略图模板匹配。整条直接扫描会把英雄身体/地面纹理
    当成图标（误报得分能到 0.95），圆环约束能把这类误报全部滤掉；实测真
    装备图标 0.87～0.90，圆环里认错的第二名一般低于 0.60。

    每个圆环只取最像的一件，并要求领先第二名 ``margin`` 分；认不准的圆环
    不猜。返回 ``[{"name", "score", "point"}, …]``，按横坐标排序；没有装备
    时返回空列表。
    """
    width, height = view.size
    x, y = point
    left = max(0, int(round((x - BOARD_ICON_HALF_WIDTH) * width)))
    right = min(width, int(round((x + BOARD_ICON_HALF_WIDTH) * width)))
    top = max(0, int(round((y - BOARD_ICON_UP) * height)))
    bottom = min(height, int(round((y + BOARD_ICON_DOWN) * height)))
    if right - left < 16 or bottom - top < 12:
        return []

    crop = np.asarray(view.crop((left, top, right, bottom)).convert("RGB"))
    gray = cv2.medianBlur(cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY), 3)
    circles = cv2.HoughCircles(
        gray,
        cv2.HOUGH_GRADIENT,
        dp=1,
        minDist=max(10, int(round(width * 0.008))),
        param1=80,
        param2=22,
        minRadius=max(6, int(round(width * 0.004))),
        maxRadius=max(8, int(round(width * 0.0075))),
    )
    if circles is None:
        return []
    centres = [
        (left + float(cx), top + float(cy), float(radius))
        for cx, cy, radius in np.round(circles[0]).astype(float)
    ]

    frame = np.asarray(view.convert("RGB"), dtype=np.uint8)
    small = cv2.resize(
        frame,
        (max(1, width // 2), max(1, height // 2)),
        interpolation=cv2.INTER_AREA,
    )
    window = small[top // 2 : max(top // 2 + 1, bottom // 2),
                   left // 2 : max(left // 2 + 1, right // 2)]
    if window.shape[0] < 8 or window.shape[1] < 8:
        return []

    # 每个圆环里各装备名的最高分。
    best: list[dict[str, tuple[float, float, float]]] = [{} for _ in centres]
    for name, icon in _equipment_icons():
        for size in sizes:
            side = max(6, int(round(size * width / 2)))
            if side > window.shape[0] or side > window.shape[1]:
                continue
            template = cv2.resize(icon, (side, side), interpolation=cv2.INTER_AREA)
            response = cv2.matchTemplate(window, template, cv2.TM_CCOEFF_NORMED)
            ys, xs = np.where(response >= threshold)
            for row, column in zip(ys, xs):
                px = left + (column + side / 2) * 2
                py = top + (row + side / 2) * 2
                score = float(response[row, column])
                for index, (cx, cy, radius) in enumerate(centres):
                    if (px - cx) ** 2 + (py - cy) ** 2 <= (radius * 1.5) ** 2:
                        if score > best[index].get(name, (-1.0, 0.0, 0.0))[0]:
                            best[index][name] = (score, px / width, py / height)
                        break

    found: list[dict[str, Any]] = []
    for scores in best:
        if not scores:
            continue
        ranked = sorted(scores.items(), key=lambda pair: pair[1][0], reverse=True)
        name, (score, px, py) = ranked[0]
        runner = ranked[1][1][0] if len(ranked) > 1 else -1.0
        if score < threshold or score - runner < margin:
            continue
        found.append({"name": name, "score": score, "point": (px, py)})
    return sorted(found, key=lambda item: item["point"][0])
