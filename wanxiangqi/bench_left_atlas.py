"""Region-template matcher for S2 bench artwork only."""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

KIND = '上部左1-3'
# Ignore the grade badge. Rank each card by its combined two-band score.
BANDS = ((.08, .23, .31, .45), (.08, .46, .31, .69))
MIN_SCORE, MIN_BAND, MIN_MARGIN = .85, .80, .12
METHOD = '左1/3双区卡图'
LEGACY, CENTER, HALF = 'left_third', 'left_2_5_center_quarter', 'left_half_center_quarter'
CENTER_METHOD = '左2/5中1/4卡图'
HALF_METHOD = '左1/2中1/4卡图'
HALF_SCORE_LIMITS = (.70, .70)  # mean, and each individual zone
BAND_SUM_THRESHOLD = 1.4
# Center quarter of the full normalized 404×564 card. The existing upper
# asset is pixel-identical to the original over this entire rectangle.
CENTER_BOX = (0, 212, 162, 353)
HALF_BOX = (0, 212, 202, 353)
_CENTER_BOXES = {CENTER: CENTER_BOX, HALF: HALF_BOX}


def _bands(profile):
    if profile == LEGACY:
        return BANDS
    if profile in _CENTER_BOXES:
        l,t,r,b = _CENTER_BOXES[profile]
        mid = (t+b)//2
        return ((l/404,t/376,r/404,mid/376), (l/404,mid/376,r/404,b/376))
    raise ValueError(f'unknown bench template profile: {profile}')


def method(profile):
    return {LEGACY: METHOD, CENTER: CENTER_METHOD, HALF: HALF_METHOD}[profile]


def _feature(image):
    return np.asarray(image.resize((12, 16), Image.Resampling.BILINEAR), dtype=np.float32)


def _unit(values):
    out = values.reshape(len(values), -1).copy()
    out -= out.mean(axis=1, keepdims=True)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-6)


@lru_cache(maxsize=3)
def bank(root, profile=LEGACY):
    root = Path(root)
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    names, bands = [], [[], []]
    regions = _bands(profile)
    for key in manifest['scenes']['备战席位']:
        row = manifest['templates'][key]
        if profile in _CENTER_BOXES:
            if row['kind'] != 'Benth' or row['category'] not in {'英雄牌','效果牌','装备牌'}:
                continue
        elif row['kind'] != KIND:
            continue
        with Image.open(root / manifest['assets'][row['asset']]['path']) as src:
            if src.size != ((404, 376) if profile in _CENTER_BOXES else (134, 376)):
                continue
            image = src.convert('RGB')
        names.append(row['name'])
        for features, (x0, y0, x1, y1) in zip(bands, regions):
            features.append(_feature(image.crop((round(x0*404), round(y0*376),
                                                 round(x1*404), round(y1*376)))))
    if profile == HALF:
        from wanxiangqi import bench_derived_atlas
        for row in bench_derived_atlas.template_rows(root):
            with Image.open(root / bench_derived_atlas.BANK_DIR / row['art']) as src:
                image = src.convert('RGB')
            w, h = image.size
            mid = round(h * 70 / 141)
            names.append(row['name'])
            bands[0].append(_feature(image.crop((0, 0, w, mid))))
            bands[1].append(_feature(image.crop((0, mid, w, h))))
        from wanxiangqi import bench_skill_atlas
        for row in bench_skill_atlas.hand_templates(root):
            path = root / bench_skill_atlas.HAND_TEMPLATE_PROFILE / row['art']
            with Image.open(path) as src:
                image = src.convert('RGB')
            if image.size != (202,141):
                raise ValueError('unexpected bench skill art size')
            names.append(row['name'])
            bands[0].append(_feature(image.crop((0,0,202,70))))
            bands[1].append(_feature(image.crop((0,70,202,141))))
    return tuple(names), tuple(_unit(np.asarray(features)) for features in bands if features)


AWAKENED_KIND = '觉醒卡上2-3'
AWAKENED_METHOD = '觉醒双区卡图'


@lru_cache(maxsize=2)
def awakened_bank(root):
    """Real S2 awakened hero variants, separate from ordinary art scores."""
    root = Path(root)
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    names, bands = [], [[], []]
    for key in manifest['scenes']['备战席位']:
        row = manifest['templates'][key]
        if (row['kind'] != AWAKENED_KIND or row['category'] != '英雄牌'
                or row.get('dataset_id') != 's2-live-20261210'
                or row.get('source_field') != 'awakeImage'):
            continue
        with Image.open(root / manifest['assets'][row['asset']]['path']) as src:
            if src.size != (404,376):
                continue
            image = src.convert('RGB')
        names.append(row['name'])
        for features, (x0,y0,x1,y1) in zip(bands, _bands(HALF)):
            features.append(_feature(image.crop((round(x0*404),round(y0*376),
                                                 round(x1*404),round(y1*376)))))
    return tuple(names), tuple(_unit(np.asarray(x)) for x in bands if x)


def awakened_match(image, box, full_width, root):
    names, matrices = awakened_bank(root)
    hit = _candidate(image, box, full_width, names, matrices, HALF)
    if hit is None:
        return None
    name, average, weakest, margin = hit
    if average >= .88 and weakest >= .80 and margin >= .075:
        return name, average
    return None


def candidate(image, box, full_width, root, profile=LEGACY):
    """Return the highest combined score for a single card across both zones."""
    return _candidate(image, box, full_width, *bank(root, profile), profile)


def _candidate(image, box, full_width, names, matrices, profile):
    x0, y0, x1, y1 = box
    fw, h = full_width, y1-y0
    min_width = _CENTER_BOXES[profile][2]/404 if profile in _CENTER_BOXES else .34
    if fw <= 0 or not .64 <= h/fw <= 1.5 or x1-x0 < round(min_width*fw):
        return None
    if not names:
        return None
    vectors = _unit(np.asarray([
        _feature(image.crop((x0+round(l*fw), y0+round(t*h),
                             x0+round(r*fw), y0+round(b*h))))
        for l,t,r,b in _bands(profile)
    ]))
    scores = np.stack([mat @ v for mat,v in zip(matrices, vectors)])
    combined = scores.mean(axis=0)
    ix = int(combined.argmax())
    name, score = names[ix], float(combined[ix])
    runner = max((float(s) for other, s in zip(names, combined) if other != name),
                 default=-1.)
    return name, score, float(scores[:, ix].min()), score-runner


def passes_art_margin(mean, margin, minimum_margin):
    """Skip separation only for a high combined score of a single candidate."""
    return mean > .90 or margin >= minimum_margin


def passes_band_sum(mean, margin, minimum_margin):
    # Both scores must refer to the same candidate.
    return 2 * mean > BAND_SUM_THRESHOLD and passes_art_margin(mean, margin, minimum_margin)


def match(image, box, full_width, root, profile=LEGACY):
    """Standalone decision, retaining the original score and separation gates."""
    hit = candidate(image, box, full_width, root, profile)
    if hit is None:
        return None
    name, score, weaker, margin = hit
    min_score, min_band = HALF_SCORE_LIMITS if profile == HALF else (MIN_SCORE, MIN_BAND)
    if score < min_score or weaker < min_band or not passes_art_margin(score, margin, MIN_MARGIN):
        return None
    return name, score
