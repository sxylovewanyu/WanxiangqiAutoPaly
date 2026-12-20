"""Match the visible part of an equipment emblem on an overlapping bench."""
from functools import lru_cache
from pathlib import Path
import json

import numpy as np
from PIL import Image

METHOD = '装备图标对齐'
X0, Y0, Y1 = .27, .27, .70
MIN_SCORE, MIN_GAP = .87, .08
OFFSETS = tuple((x, y) for x in (-.035, 0., .035)
                for y in (-.07, -.035, 0., .035, .07))


def _feature(image):
    values = np.asarray(image.resize((20,23), Image.Resampling.BILINEAR),
                        dtype=np.float32).ravel()
    values -= values.mean()
    return values / max(float(np.linalg.norm(values)), 1e-6)


@lru_cache(maxsize=2)
def _faces(root):
    root = Path(root)
    doc = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    rows = []
    for key in doc['scenes']['备战席位']:
        row = doc['templates'][key]
        if (row['category'], row['kind'], row.get('dataset_id')) != (
                '装备牌', 'Benth', 's2-live-20261210'):
            continue
        with Image.open(root/doc['assets'][row['asset']]['path']) as src:
            if src.size == (404,376):
                rows.append((row['name'], src.convert('RGB')))
    return tuple(rows)


@lru_cache(maxsize=10)
def bank(root, width_step):
    rows = _faces(root)
    if not rows:
        return (), None
    stop = width_step/20
    region = (round(X0*404), round(Y0*376), round(stop*404), round(Y1*376))
    return tuple(name for name, _ in rows), np.stack(
        [_feature(face.crop(region)) for _, face in rows])


def match(image, box, full_width, root):
    l,t,r,b = box
    h=b-t
    if not full_width or not .74 <= h/full_width <= 1.5:
        return None
    # Use only the strip before the next card, even at the largest dx.
    width_step=int(min(.72,(r-l)/full_width-.045)*20)
    if width_step<10:
        return None
    labels, vectors = bank(root,width_step)
    if len(labels)<2:
        return None
    stop=width_step/20
    queries=np.stack([_feature(image.crop((
        l+round((X0+dx)*full_width),t+round((Y0+dy)*h),
        l+round((stop+dx)*full_width),t+round((Y1+dy)*h)
    ))) for dx,dy in OFFSETS])
    scores=(vectors @ queries.T).max(axis=1)
    j=int(scores.argmax())
    other=max((float(v) for label,v in zip(labels,scores) if label!=labels[j]),default=0.)
    top=float(scores[j])
    return (labels[j],top) if top>MIN_SCORE and top-other>MIN_GAP else None
