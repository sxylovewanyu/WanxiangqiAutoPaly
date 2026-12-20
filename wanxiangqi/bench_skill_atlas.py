import cv2
from functools import lru_cache
from pathlib import Path
from PIL import Image
import numpy as np
import json

ROOT=Path(__file__).resolve().parents[1]/"图鉴/识别模板/备战棋手特技"
ICON=(.30,.22,.70,.50)
NAME=(.08,.525,.92,.645)

def crop(im,b):
    w,h=im.size
    return im.crop(tuple(round(v*(w,h)[i%2]) for i,v in enumerate(b)))

def gray(im,size):
    return np.asarray(im.convert("L").resize(size,Image.Resampling.LANCZOS))

@lru_cache(maxsize=1)
def records():
    try:
        doc=json.loads((ROOT/"manifest.json").read_text())
        return tuple(doc["cards"]) if doc.get("patch")=="2.0.1.2" else ()
    except (OSError,ValueError,KeyError,TypeError):
        return ()

@lru_cache(maxsize=1)
def bank():
    try:
        doc=json.loads((ROOT/"manifest.json").read_text())
        if doc.get("patch")!="2.0.1.2":return ()
        out=[]
        for row in doc["cards"]:
            if row["role"]!="left_skill":continue
            with Image.open(ROOT/row["icon"]) as im:
                tiles=tuple(gray(im,(w,h)) for w,h in ((32,30),(36,34),(40,38),(44,42),(48,46)))
            out.append((row,tiles))
        return tuple(out)
    except (OSError,ValueError,KeyError):
        return ()

def scores(card, entries=None):
    # Whole-width independent slot only. Compare emblem, not badges, title
    # background or the atlas description (not visible on an in-game card).
    query=gray(crop(card,(.08,.05,.92,.72)),(84,67))
    out=[]
    for row,tiles in (bank() if entries is None else entries):
        s=max(float(cv2.matchTemplate(query,t,cv2.TM_CCOEFF_NORMED).max()) for t in tiles)
        out.append((s,row))
    return sorted(out,key=lambda q:-q[0])

def identify(card):
    best=scores(card)
    if len(best)>=2 and best[0][0]>=.77 and best[0][0]-best[1][0]>=.095:
        return best[0]
    return None


# Real card faces are matched separately from the cropped wiki icons. They
# only identify a confirmed display slot and must never authorize an action.
def _display_features(card):
    parts = (((.16,.13,.86,.76),(42,42)), ((.18,.80,.84,.965),(72,16)))
    values = []
    for bounds, size in parts:
        v = gray(crop(card,bounds),size).astype(np.float32).ravel()
        v -= v.mean()
        values.append(v / max(float(np.linalg.norm(v)), 1e-6))
    return values


@lru_cache(maxsize=1)
def display_bank():
    rows = {r['key']:r for r in records() if r['role']=='left_skill'}
    refs = ROOT/'real_display/manifest.json'
    if not refs.is_file():
        return ()
    doc = json.loads(refs.read_text(encoding='utf-8'))
    if doc.get('patch')!='2.0.1.2':
        return ()
    result = []
    for sample in doc['samples']:
        if sample.get('stage')!='bench_display_only' or sample.get('key') not in rows:
            continue
        with Image.open(ROOT/sample['path']) as card:
            result.append((rows[sample['key']], *_display_features(card)))
    return tuple(result)


def identify_display(card):
    art, title = _display_features(card)
    matches = {}
    for row, ref_art, ref_title in display_bank():
        a, t = float(art @ ref_art), float(title @ ref_title)
        score = (a + t) / 2
        key = row['key']
        if key not in matches or score > matches[key][0]:
            matches[key] = (score, a, t, row)
    ranks = sorted(matches.values(), key=lambda item: -item[0])
    if not ranks:
        return None
    score, a, t, row = ranks[0]
    runner = ranks[1][0] if len(ranks)>1 else 0.
    if a >= .78 and t >= .66 and score-runner >= .10:
        return score, row
    return None


HAND_TEMPLATE_PROFILE = '备战棋手特技'


@lru_cache(maxsize=4)
def hand_templates(root):
    """Verified in-game name/art pairs for the ordinary recognition banks."""
    path = Path(root) / HAND_TEMPLATE_PROFILE / 'real_hand/manifest.json'
    if not path.is_file():
        return ()
    doc = json.loads(path.read_text(encoding='utf-8'))
    if doc.get('patch') != '2.0.1.2':
        return ()
    return tuple(row for row in doc['templates']
                 if row.get('stage') == 'bench_display_only'
                 and row.get('auto_action_verified') is False)
