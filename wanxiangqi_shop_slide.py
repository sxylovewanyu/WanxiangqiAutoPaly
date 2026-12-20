"""Expanded visual search for missed shop slots; verify the name after alignment."""
from functools import lru_cache
import json

import numpy as np
from PIL import Image
import wanxiangqi_shop_verify as verify

W,H,PY = 48,68,14
ZONES = ((9,38,6,21),(6,37,25,43),(37,48,9,39),(48,64,7,41))
WEIGHTS = (.35,.37,.22,.06)


@lru_cache(maxsize=2)
def _grid(horizontal_percent):
    px = 5 if horizontal_percent == 10 else 10
    dx = np.tile(np.arange(-px,px+1),2*PY+1)
    dy = np.repeat(np.arange(-PY,PY+1),2*px+1)
    if horizontal_percent == 20:
        # The inner 10% has already been searched and verified. Search only the added columns.
        outer = abs(dx)>5
        dx,dy = dx[outer],dy[outer]
    bias = (abs(dx)*.0015+abs(dy)*.0012).astype(np.float32)
    iy = [(dy+PY)[:,None,None]+np.arange(t,b,2)[None,:,None] for t,b,l,r in ZONES]
    ix = [(dx+px)[:,None,None]+np.arange(l,r,2)[None,None,:] for t,b,l,r in ZONES]
    return px,dx,dy,bias,iy,ix


KINDS = {"英雄牌":"英雄","效果牌":"效果牌","装备牌":"装备牌"}


def _norm(array):
    array = array.astype(np.float32)
    array -= array.mean(axis=1,keepdims=True)
    array = array.reshape(len(array),-1)
    return array / np.maximum(np.linalg.norm(array,axis=1,keepdims=True),1e-6)


@lru_cache(maxsize=1)
def _bank():
    data = json.loads((verify.TEMPLATE_DIR/"manifest.json").read_text())
    names,kinds,features = [],[],[]
    for key in data["scenes"]["商店"]:
        card = data["templates"][key]
        if card["kind"] != "主卡" or card["category"] not in KINDS:
            continue
        with Image.open(verify.TEMPLATE_DIR / data["assets"][card["asset"]]["path"]) as im:
            g = np.asarray(im.convert("RGB").resize((W,H),Image.Resampling.BILINEAR))
        features.append([_norm(g[t:b:2,l:r:2].reshape(1,-1,3))[0] for t,b,l,r in ZONES])
        names.append(card["name"])
        kinds.append(KINDS[card["category"]])
    mats = [np.stack([row[j] for row in features]) for j in range(len(ZONES))]
    return names,kinds,mats,np.not_equal.outer(names,names)


def search_window(size, box, *, horizontal_percent=20):
    """Use 20% height and, by default, 20% width per side."""
    x,y,r,b = box
    w,h = r-x,b-y
    if w < 90 or h < 120:
        return None
    px,py = round(w*horizontal_percent/100),round(h*.20)
    window = x-px,y-py,r+px,b+py
    if window[0] < 0 or window[1] < 0 or window[2] > size[0] or window[3] > size[1]:
        return None
    return window,px,py


def align(view, slot, is_back):
    """Prefer verified matches in the original region; expand sideways on a miss."""
    return _align(view,slot,is_back,10) or _align(view,slot,is_back,20)


def _align(view, slot, is_back, horizontal_percent):
    box = tuple(round(v*s) for v,s in zip(slot,view.size*2))
    window = search_window(view.size,box,horizontal_percent=horizontal_percent)
    if window is None:
        return None
    limits,px,py = window
    try:
        names,kinds,mats,distinct = _bank()
    except (OSError,ValueError,KeyError):
        return None
    grid_px,dx,dy,bias,iy,ix = _grid(horizontal_percent)
    g = np.asarray(view.crop(limits).resize((W+2*grid_px,H+2*PY),Image.Resampling.BILINEAR).convert("RGB"))
    sims = [m @ _norm(g[y,x].reshape(len(dx),-1,3)).T for m,y,x in zip(mats,iy,ix)]
    fused = sum(s*a for s,a in zip(sims,WEIGHTS))-bias
    cols = fused.argmax(axis=1)
    peaks = fused[np.arange(len(cols)),cols]
    i = int(peaks.argmax()); j = int(cols[i])
    if not distinct[i].any() or peaks[i]<.78 or peaks[i]-peaks[distinct[i]].max()<.07:
        return None
    if min(sims[0][i,j],sims[1][i,j])<.54:
        return None
    proof = verify.template_for(names[i])
    if proof is None:
        return None
    x,y,r,b = box
    sx,sy = round(int(dx[j])*px/grid_px),round(int(dy[j])*py/PY)
    hit = x+sx,y+sy,r+sx,b+sy
    card = view.crop(hit).convert("RGB")
    if is_back(card) or verify.score_fresh(card.tobytes(),(0,0,r-x,b-y),proof[0])<=proof[1]:
        return None
    region = tuple(k/s for k,s in zip(hit,view.size*2))
    return names[i],kinds[i],float(peaks[i]),hit,region
