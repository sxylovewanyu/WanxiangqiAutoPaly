#!/usr/bin/env python3
"""把全屏截图里的万象棋窗口单独裁出来，批量保存到另一个文件夹。

用法::

    python3 crop_game_window.py 转换前 转换后            # 只裁游戏画面
    python3 crop_game_window.py 转换前 转换后 --window    # 连标题栏裁整个窗口
    python3 crop_game_window.py 转换前 --dry-run          # 只报告，不写文件

扫描 ``转换前`` 目录里的图片（png/jpg/jpeg/webp），逐张找到王者万象棋窗口，
把窗口裁出来以同名同格式保存到 ``转换后``（默认 ``./转换后``）。默认裁到
**游戏画面**：不含 macOS 标题栏，并按 ``wanxiangqi_actions.detect_game_box``
的同一套规则去掉居中的纯黑留白，裁出来就是识别模块直接可用的视口；
``--window`` 时连标题栏一起裁整个窗口。

定位窗口不依赖窗口的位置/大小：先在整屏里找 macOS 标题栏（一条浅色横带
加上左端红黄绿三个窗口按钮），定出窗口的左、右、上边；底边取两侧边框
行对比度的收尾处，再用横贯窗口的整幅边缘互相校验。深色标题栏、窗口被
其他窗口遮挡、图片本身已经是游戏画面的图都识别不出来——这些图不输出、
不改动，只在报告里列出，退出码为 1（全部成功才是 0）。
"""

from __future__ import annotations

from wanxiangqi_env import ensure_dependencies

ensure_dependencies()

import argparse
import sys
from pathlib import Path
from typing import NamedTuple

from wanxiangqi_env import ensure_dependencies

ensure_dependencies()

import cv2
import numpy as np
from PIL import Image

import wanxiangqi_actions as wa


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}

# 浅色标题栏：应用宝宿主的窗口条接近 #f0f2f7（实测 2940×1912 整屏截图里
# 是 [240,242,247]）。要求整体亮、通道差小，免得把游戏画面里的浅色区域
# （棋盘、卡面）当成标题栏。
CHROME_MIN_BRIGHTNESS = 215
CHROME_MAX_SPREAD = 20
# 候选横带：行内浅色像素占比、带高相对整屏高度的范围。
BAND_MIN_ROW_FRACTION = 0.18
BAND_MIN_HEIGHT = 0.004
BAND_MAX_HEIGHT = 0.14
# 窗口左右边在横带里的列占比门槛（标题文字、右上角图标会打断少数列）。
BAND_MIN_COLUMN_FRACTION = 0.35
# 窗口按钮圆点的直径相对整屏宽度的范围（Retina 20px/2940≈0.7%）。
DOT_MIN_SIZE = 0.002
DOT_MAX_SIZE = 0.03
# 窗口边框的行对比度下限（实测内容↔桌面对比度 13~24，窗口外只有 0~5）。
EDGE_MIN_CONTRAST = 10.0
# 横贯边缘：一行里内侧 80% 宽度有多少列同时跳变才算整幅边缘（真实底边
# 实测是 1.0，游戏内部横线一般低于 0.2）。
WIDE_EDGE_SUM = 55
WIDE_EDGE_FRACTION = 0.55
# 边框对比度的“成片”判定范围：往后这么多行里还有 25% 的行量得到对比度，
# 就认为边框还没到头（游戏画面暗、桌面也暗的地方会断，实测最长 300 多行）。
EDGE_REACH_FRACTION = 0.07


class Window(NamedTuple):
    """整屏里找到的窗口：四边像素坐标（含）+ 标题栏底边（游戏画面顶边）。"""

    left: int
    top: int
    right: int
    bottom: int
    content_top: int


def _chrome_mask(arr: np.ndarray) -> np.ndarray:
    """浅色窗口条的像素掩码。"""

    a = arr.astype(np.int16)
    return (a.min(axis=2) >= CHROME_MIN_BRIGHTNESS) & (
        (a.max(axis=2) - a.min(axis=2)) <= CHROME_MAX_SPREAD
    )


def _band_rows(mask: np.ndarray) -> list[tuple[int, int]]:
    """行占比达标的连续横带 [(顶, 底), ...]，带高限制在标题栏的合理范围。"""

    height = mask.shape[0]
    rows = mask.mean(axis=1) >= BAND_MIN_ROW_FRACTION
    bands: list[tuple[int, int]] = []
    y = 0
    while y < height:
        if not rows[y]:
            y += 1
            continue
        top = y
        while y < height and rows[y]:
            y += 1
        band_height = y - top
        if BAND_MIN_HEIGHT * height <= band_height <= BAND_MAX_HEIGHT * height:
            bands.append((top, y - 1))
    return bands


def _column_runs(columns: np.ndarray, min_width: int) -> list[tuple[int, int]]:
    """达标的连续列段 [(左, 右), ...]。标题栏和相邻窗口的浅色工具条会落在
    同一批行里，靠列段分开（交界处的窗口阴影/边框就是那 1~2 列的断口）。"""

    runs: list[tuple[int, int]] = []
    left = -1
    for index, ok in enumerate(columns):
        if ok and left < 0:
            left = index
        elif not ok and left >= 0:
            if index - left >= min_width:
                runs.append((left, index - 1))
            left = -1
    if left >= 0 and len(columns) - left >= min_width:
        runs.append((left, len(columns) - 1))
    return runs


def _window_dots(arr: np.ndarray, box: tuple[int, int, int, int]) -> tuple[float, float, float] | None:
    """区域里水平一排的红黄绿窗口按钮（macOS 窗口的身份证）；
    返回红按钮的 (中心x, 中心y, 直径)，排不成一排返回 None。"""

    x0, y0, x1, y1 = box
    hsv = cv2.cvtColor(arr[y0 : y1 + 1, x0 : x1 + 1], cv2.COLOR_RGB2HSV)
    hue = hsv[..., 0].astype(int)
    saturation = hsv[..., 1]
    value = hsv[..., 2]
    masks = {
        # cv2 的色相是角度/2；红有两个色相区间。实测截图过色彩描述文件后
        # 略偏灰（红 [236,106,94]、黄 [244,191,79]、绿 [97,197,84]）。
        "red": ((hue <= 12) | (hue >= 168)) & (saturation >= 70) & (value >= 60),
        "yellow": ((hue >= 12) & (hue <= 32) & (saturation >= 70) & (value >= 80)),
        "green": ((hue >= 35) & (hue <= 85) & (saturation >= 60) & (value >= 55)),
    }
    width = arr.shape[1]

    def blobs(mask: np.ndarray) -> list[tuple[float, float, float]]:
        """圆点级连通块 [(中心x, 中心y, 直径), ...]。"""

        count, _labels, stats, centers = cv2.connectedComponentsWithStats(
            mask.astype(np.uint8), connectivity=8
        )
        found = []
        for index in range(1, count):
            x, y, blob_width, blob_height, area = stats[index]
            if not (
                DOT_MIN_SIZE * width <= blob_width <= DOT_MAX_SIZE * width
                and DOT_MIN_SIZE * width <= blob_height <= DOT_MAX_SIZE * width
            ):
                continue
            if not 0.6 <= blob_width / blob_height <= 1.6 or area < 0.55 * blob_width * blob_height:
                continue
            found.append(
                (
                    float(centers[index][0]) + x0,
                    float(centers[index][1]) + y0,
                    float(max(blob_width, blob_height)),
                )
            )
        return found

    dots = {}
    for color, mask in masks.items():
        candidates = blobs(mask)
        if not candidates:
            return None
        dots[color] = max(candidates, key=lambda dot: dot[2])
    (red_x, red_y, red_d), (yellow_x, yellow_y, yellow_d), (
        green_x,
        green_y,
        green_d,
    ) = dots["red"], dots["yellow"], dots["green"]
    if not red_x < yellow_x < green_x:
        return None
    diameter = max(red_d, yellow_d, green_d)
    if abs(red_y - yellow_y) > diameter or abs(yellow_y - green_y) > diameter:
        return None
    gap1, gap2 = yellow_x - red_x, green_x - yellow_x
    if not 0.8 * diameter <= gap1 <= 6 * diameter or not 0.8 * diameter <= gap2 <= 6 * diameter:
        return None
    if abs(gap1 - gap2) > 0.6 * min(gap1, gap2) + diameter:
        return None
    return red_x, red_y, red_d


def find_game_window(arr: np.ndarray) -> Window | None:
    """整屏里王者万象棋窗口的像素框；找不到返回 None。"""

    height, width = arr.shape[:2]
    mask = _chrome_mask(arr)
    candidates: list[tuple[bool, Window]] = []
    for band_top, band_bottom in _band_rows(mask):
        columns = mask[band_top : band_bottom + 1].mean(axis=0) >= BAND_MIN_COLUMN_FRACTION
        band_height = band_bottom - band_top
        # 同一批行里可能并排着好几个浅色窗口条（游戏标题栏旁边就是编辑器
        # 的浅色工具条），逐段试：窗口按钮属于哪段，哪段才是窗口。
        for run_left, run_right in _column_runs(columns, round(0.15 * width)):
            dot_area = (
                max(0, run_left - 2),
                max(0, band_top - band_height // 4),
                min(width - 1, run_left + int((run_right - run_left) * 0.45)),
                min(height - 1, band_bottom + band_height // 4),
            )
            dots = _window_dots(arr, dot_area)
            if dots is not None:
                # macOS 的窗口按钮固定在标题栏左端（红按钮中心离窗口左边约
                # 1.75 个按钮直径）。浅色的邻窗工具条会和标题栏连成一段列，
                # 用按钮位置校回窗口左边。
                red_x, _red_y, red_d = dots
                left_est = round(red_x - 1.75 * red_d)
                left = run_left if abs(run_left - left_est) <= 2.5 * red_d else left_est
            else:
                # 按钮可能被悬浮窗（录屏/共享胶囊）盖住：没有按钮的候选
                # 也收下，只是排在有按钮的后面。
                left = run_left
            right = run_right
            bottom = _find_bottom(arr, left, right, band_bottom)
            if bottom is None:
                continue
            # 右端也可能是被浅色面板连出去的：右边界上量不到边框，就到
            # 右半屏找纵贯内容区的最强竖边。
            if _side_strength(arr, right, band_bottom, bottom) < EDGE_MIN_CONTRAST:
                best_strength, best_x = max(
                    (
                        (_side_strength(arr, x, band_bottom, bottom), x)
                        for x in range(left + round((right - left) * 0.55), right - 8)
                    ),
                    default=(0.0, right),
                )
                if best_strength >= EDGE_MIN_CONTRAST:
                    right = best_x
                    bottom = _find_bottom(arr, left, right, band_bottom) or bottom
            content_width = right - left
            content_height = bottom - band_bottom
            if not 1.25 <= content_width / content_height <= 2.2:
                continue  # 游戏窗口不会太瘦长/太方正，量歪了换下一段
            candidates.append(
                (dots is not None, Window(left, band_top, right, bottom, band_bottom + 1))
            )
    # 同一屏里可能有好几个窗口条（游戏、编辑器、访达……）：有窗口按钮的
    # 优先，同档里游戏窗口基本总是最大的那个。
    best = max(
        candidates,
        key=lambda item: (item[0], item[1].right - item[1].left),
        default=None,
    )
    return best[1] if best is not None else None


def _find_bottom(arr: np.ndarray, left: int, right: int, band_bottom: int) -> int | None:
    """窗口底边：两侧边框对比度的收尾处，再与横贯窗口的整幅边缘对表。

    边框对比度在窗口边上是一段一段的（游戏画面暗、桌面也暗的地方量不到
    对比度，实测最长断 300 多行），所以看“这行之后还有没有成片的对比度”
    而不是连续性。收尾处和整幅边缘按支持数对表：哪条整幅边缘两侧都认，
    哪条就是底边（窗口下方的终端/面板边缘往往只骗过一侧）。
    """

    height, width = arr.shape[:2]
    window_width = right - left
    reach = max(80, round(EDGE_REACH_FRACTION * height))

    def edge_end(inside: slice, outside: slice) -> int | None:
        """这条侧边“往后还有成片对比度”的最后一行。"""

        difference = np.abs(
            arr[:, inside].astype(np.int16) - arr[:, outside].astype(np.int16)
        ).mean(axis=(1, 2))
        hits = (difference >= EDGE_MIN_CONTRAST).astype(float)
        rolling = np.convolve(hits, np.ones(reach) / reach, mode="valid")
        lively = np.where(rolling >= 0.25)[0]
        lively = lively[lively > band_bottom]
        last = int(lively.max()) if len(lively) else None
        return last

    ends = [
        end
        for end in (
            edge_end(slice(left + 2, left + 7), slice(left - 7, left - 2))
            if left >= 7
            else None,
            edge_end(slice(right - 7, right - 2), slice(right + 2, right + 7))
            if right + 7 <= width - 1
            else None,
        )
        if end is not None
    ]

    # 横贯窗口的整幅边缘：游戏内部横线一般到不了 0.55 的列占比。
    inner_left = left + round(window_width * 0.1)
    inner_right = right - round(window_width * 0.1)
    span = arr[band_bottom:height, inner_left:inner_right].astype(np.int16)
    jump = np.abs(np.diff(span, axis=0)).sum(axis=2)
    fractions = (jump >= WIDE_EDGE_SUM).mean(axis=1)
    wide_edges = []
    for index, fraction in enumerate(fractions):
        y = band_bottom + index
        if fraction < WIDE_EDGE_FRACTION or y - band_bottom < 0.12 * window_width:
            continue
        if y - band_bottom > 1.3 * window_width:
            continue
        if _is_bar_edge(span, index):
            continue  # 黑边留白的边，不是窗口底边
        wide_edges.append(y)

    if wide_edges and ends:
        def support(y: int) -> int:
            return sum(1 for end in ends if abs(y - end) <= 0.12 * window_width)

        # 同分取小的 y：真底边在窗口里，骗人的整幅边缘都在窗口下方。
        return max(wide_edges, key=lambda y: (support(y), -y))
    if ends:
        return round(sum(ends) / len(ends))
    return wide_edges[-1] if wide_edges else None


def _side_strength(arr: np.ndarray, x: int, y0: int, y1: int) -> float:
    """纵向 x 上内容区 [y0, y1] 的平均内外对比度：窗口边框纵贯全程，值高。"""

    if x - 7 < 0 or x + 7 > arr.shape[1] - 1:
        return 0.0
    inside = arr[y0:y1, x + 2 : x + 7].astype(np.int16)
    outside = arr[y0:y1, x - 7 : x - 2].astype(np.int16)
    return float(np.abs(inside - outside).mean())


def _is_bar_edge(span: np.ndarray, index: int) -> bool:
    """整幅边缘是不是纯黑留白的边（上下 40 行有一侧几乎全黑）。"""

    black = (span <= 4).all(axis=2).mean(axis=1)
    above = black[max(0, index - 40) : max(1, index - 1)]
    below = black[index + 2 : index + 42]
    return bool(
        (len(above) > 20 and above.mean() >= 0.95)
        or (len(below) > 20 and below.mean() >= 0.95)
    )


def crop_box(arr: np.ndarray, *, window: bool = False) -> tuple[tuple[int, int, int, int] | None, str]:
    """这张整屏截图该裁的像素框 (left, top, right, bottom)；失败给原因。"""

    found = find_game_window(arr)
    if found is None:
        return None, "未找到万象棋窗口（图片可能不是带标题栏的整屏截图）"
    if window:
        box = (found.left, found.top, found.right + 1, found.bottom + 1)
    else:
        # 标题栏底边已经量在 content_top 里（detect_game_box 的探边在
        # “白色面板+标题栏”连成一片时会停错行，不再重复探）；黑边留白按
        # 识别模块的同一套规则去掉。
        box = (found.left, found.content_top, found.right + 1, found.bottom + 1)
        box = wa._strip_black_bars(Image.fromarray(arr), box)
    crop_width, crop_height = box[2] - box[0], box[3] - box[1]
    if crop_width < 200 or crop_height < 120 or not 1.0 <= crop_width / crop_height <= 2.6:
        return None, f"窗口定位结果异常（{crop_width}×{crop_height}），跳过"
    return box, ""


def process(path: Path, *, window: bool) -> tuple[Image.Image | None, tuple[int, int, int, int] | None, str]:
    """量一张图该裁的框；返回 (原图, 裁切框, 错误原因)，不写文件。"""

    try:
        image = Image.open(path).convert("RGB")
    except OSError as exc:
        return None, None, f"读不出图片：{exc}"
    box, error = crop_box(np.asarray(image), window=window)
    if box is None:
        return None, None, error
    return image, box, ""


def unify_bottoms(
    boxes: list[tuple[int, int, int, int]],
) -> list[tuple[int, int, int, int]]:
    """窗口位置/大小相同的图共用同一条底边：窗口没动过，裁切框就该一样。

    底边靠边框/横贯边缘量，暗场景里可能少量几十像素（游戏画面和窗口外
    都是暗色时边框消失）；同批截图里只要有一张量到了更靠下的底边，就
    统一用最长的那个，免得把游戏 UI 裁掉。
    """

    def group_key(box: tuple[int, int, int, int]) -> tuple[int, int, int]:
        return box[0] // 5 * 5, box[1] // 20 * 20, box[2] // 5 * 5

    tallest: dict[tuple[int, int], int] = {}
    for left, top, right, bottom in boxes:
        key = group_key((left, top, right, 0))
        tallest[key] = max(tallest.get(key, 0), bottom)
    unified = []
    for left, top, right, bottom in boxes:
        key = group_key((left, top, right, 0))
        shared = tallest[key]
        if shared - bottom > 0 and shared - bottom <= 0.15 * (bottom - top):
            bottom = shared
        unified.append((left, top, right, bottom))
    return unified


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="把转换前文件夹里的全屏截图逐张裁出万象棋窗口，保存到转换后。",
    )
    parser.add_argument("src", metavar="转换前", help="放全屏截图的文件夹")
    parser.add_argument(
        "dst", metavar="转换后", nargs="?", default="转换后",
        help="保存裁切结果的文件夹（默认 ./转换后）",
    )
    parser.add_argument(
        "--window", action="store_true",
        help="连标题栏一起裁整个窗口（默认只裁游戏画面）",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="只打印每张图的检测结果，不写文件",
    )
    args = parser.parse_args(argv)

    src, dst = Path(args.src), Path(args.dst)
    if not src.is_dir():
        print(f"转换前 文件夹不存在：{src}", file=sys.stderr)
        return 2
    files = sorted(
        path for path in src.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    )
    if not files:
        print(f"{src} 里没有图片（支持 {'/'.join(sorted(IMAGE_SUFFIXES))}）", file=sys.stderr)
        return 2
    if not args.dry_run:
        dst.mkdir(parents=True, exist_ok=True)

    results: list[tuple[Path, Image.Image, tuple[int, int, int, int]]] = []
    reports: list[str] = []
    failed = 0
    for path in files:
        image, box, error = process(path, window=args.window)
        if box is None:
            failed += 1
            reports.append(f"{path.name}  未识别：{error}")
            continue
        results.append((path, image, box))

    if results:
        unified = unify_bottoms([box for _path, _image, box in results])
        results = [(path, image, box) for (path, image, _box), box in zip(results, unified)]

    for path, image, box in results:
        left, top, right, bottom = box
        if not args.dry_run:
            out = dst / path.name
            if path.suffix.lower() in {".jpg", ".jpeg"}:
                image.crop(box).save(out, quality=95)
            else:
                image.crop(box).save(out)
        action = "将裁" if args.dry_run else "已裁"
        reports.append(
            f"{path.name}  {action} 窗口({left},{top})-({right - 1},{bottom - 1})"
            f" → {right - left}×{bottom - top}  → {dst / path.name}"
        )
    print("\n".join(reports))
    print(f"完成 {len(results)} 张，未识别 {failed} 张。")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
