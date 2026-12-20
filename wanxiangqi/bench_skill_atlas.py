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
