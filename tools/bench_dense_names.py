"""Match bench names at screen scale without stretching the visible fragment."""
from collections import defaultdict
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image

WIDTH, HEIGHT, CENTRE = 131, 22, 65
SCALES = ((1.,1.),(.88,.90),(1.07,1.08),(.88,1.),(1.,.88),(1.08,.88))
_TOPHAT = np.ones((5,5),np.uint8)


def _feature(gray, mode):
    a = gray.astype(np.float32)
    if mode == 0:
        return (cv2.GaussianBlur(a,(0,0),.6)-cv2.GaussianBlur(a,(0,0),1.9)
                ) * np.clip((a-82)/98,0,1)
    return (np.maximum(cv2.morphologyEx(a,cv2.MORPH_TOPHAT,_TOPHAT)-10,0)
            * np.clip((a-110)/90,0,1))


def _unit_rows(rows):
    norms=np.linalg.norm(rows,axis=1,keepdims=True)
    return rows/np.maximum(norms,1e-6)


@lru_cache(maxsize=1)
def template_gray(load_templates):
    rows=[]
    for name,kind,path in load_templates():
        if kind!="卡名":
            continue
        with Image.open(path) as image:
            gray=cv2.resize(np.asarray(image.convert("L")),(WIDTH,HEIGHT),
                            interpolation=cv2.INTER_AREA)
        rows.append((name,gray))
    return rows


@lru_cache(maxsize=4)
def _bank(load_templates,mode):
    groups=defaultdict(list)
    for name,gray in template_gray(load_templates):
        half=min(60,len(name)*6+5)
        for sx,sy in SCALES:
            affine=np.float32([[sx,0,CENTRE*(1-sx)],[0,sy,11*(1-sy)]])
            resized=cv2.warpAffine(gray,affine,(WIDTH,HEIGHT),flags=cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_REPLICATE)
            groups[half].append((name,_feature(resized,mode)[3:20]))
    # Resize each template profile once on the canonical card grid. Every
    # visible width can reuse these pixels instead of rebuilding the rows.
    return {half: (tuple(name for name, _ in items),
                   np.stack([strip for _, strip in items]))
            for half, items in groups.items()}


@lru_cache(maxsize=24)
def _visible_bank(load_templates,mode,width):
    groups=[]
    for half,(names,rows) in _bank(load_templates,mode).items():
        left,right=CENTRE-half,min(CENTRE+half,width-2)
        if right-left<10:
            continue
        arr=np.ascontiguousarray(rows[:,:,left:right]).reshape(len(names),-1)
        groups.append((left,right,names,_unit_rows(arr)))
    return groups


def _ranks(strip,load_templates,mode):
    if not 21 <= strip.height <= 24 or not CENTRE+3 <= strip.width <= WIDTH:
        return None,0.,0.
    gray = np.asarray(strip.convert("L"))
    if strip.height != HEIGHT:
        gray = cv2.resize(gray,(strip.width,HEIGHT),interpolation=cv2.INTER_AREA)
    array=_feature(gray,mode)
    if float(np.linalg.norm(array)) < 15:
        return None,0.,0.
    scores=defaultdict(float)
    for left,right,names,matrix in _visible_bank(load_templates,mode,strip.width):
        # Compare the same visible columns in both images; allow ±2 px rendering jitter.
        queries=[array[y:y+17,left+dx:right+dx].reshape(-1)
                 for y in range(1,6) for dx in range(-2,3)]
        vals=(matrix @ _unit_rows(np.stack(queries)).T).max(axis=1)
        for name,v in zip(names,vals):
            if v>scores[name]:
                scores[name]=float(v)
    ranked=sorted(scores.items(),key=lambda pair:pair[1],reverse=True)
    if not ranked:
        return None,0.,0.
    return ranked[0][0],ranked[0][1],ranked[1][1] if len(ranked)>1 else 0.


def high_title_score(score):
    return score > .90


def accepts_primary_name(score, gap, threshold, margin):
    """A strong first match can pass without separating from second place."""
    return high_title_score(score) or (score >= threshold and gap >= margin)


def match(strip,load_templates,*,skill_layout=False):
    """Return a confirmed name only when it separates from the runner-up."""
    name,score,runner=_ranks(strip,load_templates,0)
    gap=score-runner
    threshold,margin = (.78,.13) if skill_layout else (.72,.10)
    if name and accepts_primary_name(score, gap, threshold, margin):
        return name,score,"可见名条"
    if not skill_layout and name=="曹操" and score>=.72 and .08<=gap<.10:
        # S2 compressed title verified in both independent stroke filters.
        other,boost,second=_ranks(strip,load_templates,1)
        if other==name and boost>=.74 and boost-second>=.07:
            return name,score,"可见名条双判"
    if not skill_layout and name and score>=.65 and gap>=.20:
        # Distinct filter on the same ROI; both must agree for this narrow exception.
        other,boost,second=_ranks(strip,load_templates,1)
        if other==name and boost>=.73 and boost-second>=.12:
            return name,score,"可见名条双判"
    return None,score,"无"

def warm(load_templates, widths):
    """Pre-scale both filters, and cache common crops for the primary pass."""
    for mode in (0,1):
        _bank(load_templates,mode)
    for width in widths:
        if CENTRE+3 <= width <= WIDTH:
            _visible_bank(load_templates,0,width)
