"""Recognize the embossed shop card-back emblem without sampling title brightness."""
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image

from wanxiangqi.paths import ROOT

TEMPLATE_DIR = ROOT / "config" / "shop_back_templates"
CARD_SIZE = (96, 134)
COLORS = ("gray", "brown", "blue", "red", "orange", "green")
SCALE_PAIRS = ((1.0, 1.0), (.84, .97), (.72, .94), (1.10, 1.04))
BACK_THRESHOLD = .53


def _relief(gray):
    gray = np.asarray(gray, dtype=np.float32)
    return cv2.GaussianBlur(gray, (0, 0), 1.15) - cv2.GaussianBlur(gray, (0, 0), 4.2)


@lru_cache(maxsize=1)
def _templates():
    base = []
    for color in COLORS:
        try:
            with Image.open(TEMPLATE_DIR / (color + ".png")) as img:
                if img.size != (68, 63):
                    continue
                emblem = _relief(img.convert("L"))[14:49, 14:54].copy()
        except (OSError, ValueError):
            continue
        if float(emblem.std()) > .1:
            base.append(emblem)
    return tuple(
        cv2.resize(emblem, None, fx=sx, fy=sy, interpolation=cv2.INTER_LINEAR)
        for sx, sy in SCALE_PAIRS for emblem in base
    )


def _scores(card, templates):
    if card.width < 16 or card.height < 16 or not templates:
        return
    raw = card.convert("L").resize(CARD_SIZE, Image.Resampling.BILINEAR)
    search = _relief(raw)[23:105, 12:84].copy()
    for template in templates:
        yield float(cv2.matchTemplate(search, template, cv2.TM_CCOEFF_NORMED).max())


def match_score(card):
    """Highest template correlation for offline diagnostics."""
    return max(_scores(card, _templates()), default=0.0)


def looks_like_card_back(card):
    """Only a positive emblem match may skip regular shop recognition."""
    return any(score >= BACK_THRESHOLD for score in _scores(card, _templates()))
