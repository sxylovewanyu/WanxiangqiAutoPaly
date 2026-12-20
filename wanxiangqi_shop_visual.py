"""Scoped visual fallback for the S2 shop card 暃 (OCR often reads it as 罪)."""
from functools import lru_cache
import json

import cv2
import numpy as np
from PIL import Image

import wanxiangqi_shop_verify as title_verify

from wanxiangqi.paths import ROOT

_REFERENCE = ROOT / "config" / "shop_fei_s2.npz"
_KERNEL = np.ones((15, 15), dtype=np.uint8)


def fei_features(card):
    """Build separate appearance and title features from one normalized card."""
    gray = np.asarray(card.convert("L"))
    art = cv2.resize(gray[49:181, 30:232], (36, 24), interpolation=cv2.INTER_AREA)
    ink = cv2.morphologyEx(gray[188:231, 104:158], cv2.MORPH_TOPHAT, _KERNEL)
    title = cv2.resize(ink, (27, 22), interpolation=cv2.INTER_AREA)
    return art, title


@lru_cache(maxsize=1)
def _fei_reference():
    try:
        with np.load(_REFERENCE, allow_pickle=False) as data:
            art, title = data["art"], data["title"]
        if art.shape == (24, 36) and title.shape == (22, 27) and art.dtype == title.dtype == np.uint8:
            return art, title
    except (OSError, ValueError, KeyError):
        pass
    return None


def _similarity(sample, template):
    return float(cv2.matchTemplate(sample, template, cv2.TM_CCOEFF_NORMED)[0, 0])


def is_shop_fei(card):
    """Require both the portrait and the single glyph; don't alias OCR text."""
    ref = _fei_reference()
    if ref is None:
        return False
    art, title = fei_features(card)
    return _similarity(art, ref[0]) >= .96 and _similarity(title, ref[1]) >= .88


def _shop_portrait_vector(card):
    gray = np.asarray(card.resize((262, 364)).convert("L"))
    vector = cv2.resize(gray[43:182, 28:234], (36, 24),
                        interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
    vector -= vector.mean()
    return vector / max(float(np.linalg.norm(vector)), 1e-6)


class GuardedShopArt:
    """New portraits shortlist a name; they cannot win without its title."""

    def __init__(self, entries):
        self.entries = []
        vectors = []
        for category, name, path in entries:
            try:
                with Image.open(path) as image:
                    vector = _shop_portrait_vector(image)
            except (OSError, ValueError, cv2.error):
                continue
            self.entries.append((category, name))
            vectors.append(vector)
        self.vectors = np.stack(vectors) if vectors else None

    def match(self, card):
        if self.vectors is None:
            return None
        similarities = self.vectors @ _shop_portrait_vector(card)
        best = int(np.argmax(similarities))
        likeness = float(similarities[best])
        if likeness < .82:
            return None
        if len(similarities) > 1:
            second = float(np.partition(similarities, -2)[-2])
            if likeness - second < .10:
                return None
        category, name = self.entries[best]
        rule = title_verify.template_for(name)
        if rule is None:
            return None
        image = card.convert("RGB")
        title = title_verify.score_fresh(
            image.tobytes(), (0, 0, *image.size), rule[0]
        )
        if title <= rule[1]:
            return None
        return category, name, min(likeness, title / 100)

_YAO_BOXES = ((101, 44, 199, 154), (83, 71, 189, 173))


@lru_cache(maxsize=1)
def _yao_portrait_templates():
    """Use the existing shop image, with the figure centered, not its left edge."""
    directory = title_verify.TEMPLATE_DIR
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        entry = next(
            manifest["templates"][key] for key in manifest["scenes"]["商店"]
            if manifest["templates"][key]["name"] == "曜"
            and manifest["templates"][key]["kind"] == "主卡"
        )
        path = directory / manifest["assets"][entry["asset"]]["path"]
        with Image.open(path) as im:
            image = im.convert("RGB").resize(title_verify.SIZE)
            return tuple(np.asarray(image.crop(box)) for box in _YAO_BOXES)
    except (OSError, KeyError, ValueError, TypeError, StopIteration):
        return ()


def shop_yao_score(card):
    """Return a score only when both portrait patches and the exact title agree."""
    templates = _yao_portrait_templates()
    if len(templates) != len(_YAO_BOXES):
        return None
    im = card.convert("RGB").resize(title_verify.SIZE)
    data = np.asarray(im)
    scores, positions = [], []
    for (x, y, right, bottom), template in zip(_YAO_BOXES, templates):
        candidate = np.ascontiguousarray(data[y-10:bottom+10, x-12:right+12])
        response = cv2.matchTemplate(candidate, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, pos = cv2.minMaxLoc(response)
        if score < .74:
            return None
        scores.append(score)
        positions.append(pos)
    if max(abs(a - b) for a, b in zip(*positions)) > 2:
        return None
    rule = title_verify.template_for("曜")
    if rule is None:
        return None
    # Use the same full-resolution title crop as the existing verifier.
    rgb = card.convert("RGB")
    title = title_verify.score_fresh(rgb.tobytes(), (0, 0, *rgb.size), rule[0])
    return min(*scores, title / 100) if title > rule[1] else None
