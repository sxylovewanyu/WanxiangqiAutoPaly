"""Read-only, versioned two-region hash fallback for game card identities."""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
import logging
import os
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
REFERENCE = ROOT / "图鉴/识别模板/manifest.json"
SPECIAL = ROOT / "图鉴/识别模板/专项牌面/manifest.json"
INDEX_FILE = ROOT / "config/card_hash_s2.npz"
REVIEWED = ROOT / "config/card_hash_reviewed_samples.json"
log = logging.getLogger(__name__)
SCHEMA = 2
NAME_SHAPE = (12, 36)
ART_SHAPE = (18, 27)
ART_BITS = 7
NAME_BITS = 10
# Separate normalized title and artwork thresholds. Never accept an art-only hit.
NAME_MIN = .875
ART_MIN = .94
MIN_MARGIN = .040
MAX_BUCKET = 500


def reference_digest():
    return sha256(REFERENCE.read_bytes() + b"\0" + SPECIAL.read_bytes() + b"\0" + REVIEWED.read_bytes()).hexdigest()


class Features(NamedTuple):
    art_hash: int
    title_hash: int
    art: np.ndarray
    title: np.ndarray
    profile: tuple[str, int, int]


class Match(NamedTuple):
    name: str
    category: str
    title_score: float
    art_score: float


def _bits(area):
    low = cv2.dct(cv2.resize(area.astype(np.float32), (16, 16), interpolation=cv2.INTER_AREA))
    coeff = low[:8, :8].ravel()
    selected = coeff > np.median(coeff[1:])
    selected[0] = False
    return int.from_bytes(np.packbits(selected).tobytes(), "little")


def _quantize(signal):
    a = signal.astype(np.float32)
    a -= a.mean()
    lim = float(np.max(np.abs(a)))
    return np.rint(a * (126 / max(1., lim))).astype(np.int8).ravel()


def _normal(rows):
    arr = rows.astype(np.float32)
    length = np.linalg.norm(arr, axis=-1, keepdims=True)
    return arr / np.maximum(length, 1e-5)


def extract(card, scene):
    w, h = card.size
    if scene == "shop":
        if (w, h) != (262, 364):
            return None
        ar = (24, 83, 238, 185)
        tr = (47, 193, 215, 228)
    elif scene in ("bench", "bench_dark"):
        if h not in (139, 144) or not 85 <= w <= 156:
            return None
        ar = (11, 32, min(141, w - 5), round(h * .77))
        tr = (12, round(h * .80), min(143, w - 1), round(h * .99))
    else:
        return None
    gray = np.asarray(card.convert("L"))
    y, x = tr[1], tr[0]
    patch = gray[y:tr[3], x:tr[2]].astype(np.float32)
    # Use bright local glyph contrast instead of the card background or a flat slot.
    bg = cv2.GaussianBlur(patch, (0, 0), 2.4)
    if scene == "bench_dark":
        text = np.maximum(bg - patch - 7, 0) * np.clip((164 - patch) / 100, 0, 1)
    else:
        text = np.maximum(patch - bg - 5, 0) * np.clip((patch - 86) / 104, 0, 1)
    if np.count_nonzero(text > 13) < 16 or float(np.max(text)) < 22:
        return None
    a = cv2.resize(gray[ar[1]:ar[3], ar[0]:ar[2]], ART_SHAPE[::-1], interpolation=cv2.INTER_AREA)
    t = cv2.resize(text, NAME_SHAPE[::-1], interpolation=cv2.INTER_AREA)
    if float(a.std()) < 11 or float(t.std()) < 2.0:
        return None
    return Features(_bits(a), _bits(t), _quantize(a), _quantize(t), (scene, w, h))


class Index:
    def __init__(self, features, names, cats):
        self.features = list(features)
        self.names = tuple(names)
        self.cats = tuple(cats)
        if len(self.features) != len(self.names) or len(self.names) != len(self.cats):
            raise ValueError("hash records and labels differ")
        self.bands = defaultdict(list)
        for i, feature in enumerate(self.features):
            for j in range(8):
                key = (*feature.profile, j, (feature.art_hash >> (8 * j)) & 255)
                self.bands[key].append(i)
        self.art = _normal(np.asarray([f.art for f in self.features], dtype=np.int8))
        self.title = _normal(np.asarray([f.title for f in self.features], dtype=np.int8))

    def candidates(self, f):
        scene, w, h = f.profile
        # Bench cards may differ by 1 px at a rounded slot boundary; never
        # mix dense and full-width cards or the two vertical layouts.
        widths = (w,) if scene == "shop" else (w, w - 1, w + 1)
        candidates = set()
        for ww in widths:
            for j in range(8):
                hits = self.bands.get((scene, ww, h, j, (f.art_hash >> (8 * j)) & 255), ())
                if len(hits) <= MAX_BUCKET:
                    candidates.update(hits)
        return sorted(candidates)

    def match(self, f):
        if f is None or not self.features:
            return None
        hits = [i for i in self.candidates(f)
                if (f.art_hash ^ self.features[i].art_hash).bit_count() <= ART_BITS
                and (f.title_hash ^ self.features[i].title_hash).bit_count() <= NAME_BITS]
        if not hits:
            return None
        art = self.art[hits] @ _normal(f.art)
        title = self.title[hits] @ _normal(f.title)
        good = [(float(a) * .35 + float(t) * .65, i, float(t), float(a))
                for i, a, t in zip(hits, art, title)
                if a >= ART_MIN - .04 and t >= NAME_MIN - .08]
        good.sort(reverse=True)
        if not good:
            return None
        score, i, t, a = good[0]
        if t < NAME_MIN or a < ART_MIN:
            return None
        name = self.names[i]
        if any((self.names[j],self.cats[j]) != (name,self.cats[i]) and score - s < MIN_MARGIN
               for s, j, _, _ in good[1:]):
            return None
        return Match(name, self.cats[i], t, a)


@lru_cache(maxsize=1)
def load_index():
    try:
        with np.load(INDEX_FILE, allow_pickle=False) as d:
            if int(d["schema"]) != SCHEMA or str(d["reference"]) != reference_digest():
                return None
            return Index(
                [Features(int(a), int(t), v, tv, (str(s), int(w), int(h)))
                 for a,t,v,tv,s,w,h in zip(d["ah"],d["th"],d["art"],d["title"],d["scene"],d["w"],d["h"],strict=True)],
                d["names"].tolist(), d["cats"].tolist()
            )
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        log.warning("牌面哈希索引无法加载（沿用原识别）：%s", exc)
        return None


def enabled():
    return os.environ.get("WXQ_CARD_HASH", "1") != "0"


def warm():
    if enabled():
        load_index()


def lookup(card, scene):
    if not enabled():
        return None
    db = load_index()
    return db.match(extract(card, scene)) if db is not None else None
