"""启动动画上只匹配固定标志和入口文字，背景不参与页面分类。"""
from functools import lru_cache

import cv2
import numpy as np

from .paths import ROOT

LABEL = "局外-点击进入游戏"


def _edges(gray):
    pixels = gray.astype(np.float32)
    return pixels - cv2.GaussianBlur(pixels, (0, 0), 1.4)


@lru_cache(maxsize=1)
def _templates():
    try:
        with np.load(ROOT / "config/state_templates/login_entry.npz") as archive:
            return tuple((_edges(archive[f"entry{i}"]), _edges(archive[f"logo{i}"]))
                         for i in range(2))
    except (OSError, KeyError, ValueError):
        return ()


def locate(gray):
    """在 552×345 规则画布中定位两种宽高比的入口，返回实际命中的文字框。"""
    area = _edges(gray[284:322, 230:322])
    for text, logo in _templates():
        _, score, _, (x, y) = cv2.minMaxLoc(
            cv2.matchTemplate(area, text, cv2.TM_CCOEFF_NORMED)
        )
        if score < .82:
            continue
        title = _edges(gray[:40, :110])
        logo_score = cv2.matchTemplate(title, logo, cv2.TM_CCOEFF_NORMED).max()
        if logo_score >= .8:
            l, t = x + 230, y + 284
            return min(score, float(logo_score)), (l, t, l + text.shape[1], t + text.shape[0])
    return None


def verify_entry(old, new, bounds):
    """两帧同一位置都须保留完整文字笔画，防止转场消失后重复点击。"""
    l, t, r, b = bounds
    w, h = r - l, b - t
    if min(w, h) < 10 or len(old) != len(new) or len(old) != w*h*3:
        return 0.0

    def strokes(raw):
        rgb = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        image = cv2.resize(gray, (116, 20), interpolation=cv2.INTER_AREA)
        return _edges(image)

    a, b = strokes(old), strokes(new)
    if min(a.std(), b.std()) < 12:
        return 0.0
    # 分段比较，避免单个字被遮挡时其余文字仍然拉高总分。
    score = min(float(cv2.matchTemplate(x, y, cv2.TM_CCORR_NORMED)[0, 0])
                for x, y in zip(np.array_split(a, 3, axis=1), np.array_split(b, 3, axis=1)))
    return score * 100 if score >= .90 else 0.0


LOADING = "局外-启动加载中"


def loading(view):
    """启动插画没有操作目标。蓝色进度条和右侧百分号必须同时可见。"""
    w, h = view.size
    if w < 550 or h < 340:
        return False

    def patch(left, top, right, bottom):
        return view.crop((round(w*left), round(h*top), round(w*right), round(h*bottom)))

    bar = np.asarray(patch(.082, .958, .103, .965).convert("RGB"))
    red, green, blue = cv2.split(bar)
    if np.mean((red < 95) & (green > 70) & (green < 160) & (blue > 190)) < .55:
        return False
    # 百分号由左上、右下两个圆和中间斜杠组成。只检查该固定符号，不猜进度数值。
    mark = patch(.893, .928, .924, .969).convert("L").resize((68, 56))
    mask = (np.asarray(mark) > 158).astype(np.uint8)
    components = cv2.connectedComponentsWithStats(mask)[2][1:]
    expected = ((15, 16, 23, 22), (31, 28, 34, 46), (46, 40, 23, 22))
    return all(any(abs(x+cw/2-cx) <= 5 and abs(y+ch/2-cy) <= 5
                   and abs(cw-ew) <= 6 and abs(ch-eh) <= 6
                   for x, y, cw, ch, _ in components)
               for cx, cy, ew, eh in expected)
