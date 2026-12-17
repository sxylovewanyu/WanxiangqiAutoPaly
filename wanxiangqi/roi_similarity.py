"""Compare two same-size RGB target patches, without OCR or moving a click."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Score:
    passed: bool
    ssim: float
    changed: float
    mean_diff: float
    local_changes: int
    shift: tuple[int,int] = (0,0)
    gray_bias: int = 0

    @property
    def similarity(self):
        return 100.*self.ssim if self.passed else 0.


REJECT = Score(False,0.,1.,255.,0)
EXACT = Score(True,1.,0.,0.,0)
CHANGED_PERCENT_CUTOFF = 20  # exclusive percentage of aligned crop pixels


def _ssim(a,b):
    # Windowed SSIM, not one global correlation that can hide a changed glyph.
    x,y=a.astype(np.float32),b.astype(np.float32)
    f=lambda v:cv2.boxFilter(v,-1,(7,7),normalize=True,borderType=cv2.BORDER_REFLECT_101)
    mx,my=f(x),f(y)
    vx,vy=np.maximum(0.,f(x*x)-mx*mx),np.maximum(0.,f(y*y)-my*my)
    cov=f(x*y)-mx*my
    l=(2*mx*my+6.5025)/(mx*mx+my*my+6.5025)
    c=(2*cov+58.5225)/(vx+vy+58.5225)
    return float(np.clip(np.mean(l*c),0.,1.))


def _measure(a,b,g,h,shift=(0,0)):
    delta_gray=g.astype(np.int16)-h
    # Small same-direction light changes are benign; hue changes still count.
    gap=int(np.median(delta_gray))
    bias=max(-4,min(4,gap))
    rgb=a.astype(np.int16)-b-bias
    intensity=np.abs(delta_gray-bias)
    chroma=np.max(np.abs(rgb),axis=2)
    differing=(intensity>13)|(chroma>20)
    changed_count=int(np.count_nonzero(differing))
    fraction=changed_count/differing.size
    mean=float(np.mean(chroma))
    strong=(intensity>20)|(chroma>30)
    # A few changed pixels far apart are noise; a compact changed stroke is not.
    local=cv2.boxFilter(strong.astype(np.float32),-1,(9,9),normalize=False,
                        borderType=cv2.BORDER_CONSTANT)
    local_count=int(np.max(local))
    if (100*changed_count >= CHANGED_PERCENT_CUTOFF*differing.size
            or mean>3.5):
        return Score(False,0.,fraction,mean,local_count,shift,bias)
    adjusted=np.clip(h.astype(np.int16)+bias,0,255).astype(np.uint8)
    ssim=_ssim(g,adjusted)
    return Score(ssim>=.974,ssim,fraction,mean,local_count,shift,bias)


def compare(old: bytes, new: bytes, size: tuple[int,int]) -> Score:
    w,h=size
    if min(w,h)<1 or len(old)!=w*h*3 or len(new)!=len(old):
        return REJECT
    if old==new:
        return EXACT
    a,b=(np.frombuffer(buf,np.uint8).reshape(h,w,3) for buf in (old,new))
    g,k=(cv2.cvtColor(v,cv2.COLOR_RGB2GRAY) for v in (a,b))
    base=_measure(a,b,g,k)
    if base.passed or min(w,h)<20 or w*h>350_000:
        return base
    # Registration is at most ±2 native pixels. Require unique, strong
    # grayscale edge evidence before permitting any offset.
    margin=2
    ga,kb=(v.astype(np.float32) for v in (g,k))
    ga-=cv2.GaussianBlur(ga,(0,0),1.2)
    kb-=cv2.GaussianBlur(kb,(0,0),1.2)
    stamp=ga[margin:-margin,margin:-margin]
    if float(stamp.std())<2.5 or float(kb.std())<2.5:
        return base
    response=cv2.matchTemplate(kb,stamp,cv2.TM_CCOEFF_NORMED)
    _,peak,_,(xx,yy)=cv2.minMaxLoc(response)
    if peak<.955 or peak-float(response[margin,margin])<.035:
        return base
    runner=np.copy(response);runner[yy,xx]=-1.
    if peak-float(runner.max())<.02:
        return base
    dx,dy=xx-margin,yy-margin
    # Score the full overlapping region, not just the template center.
    ax,ay=max(0,-dx),max(0,-dy)
    bx,by=ax+dx,ay+dy
    nw,nh=w-abs(dx),h-abs(dy)
    u=np.s_[ay:ay+nh,ax:ax+nw];v=np.s_[by:by+nh,bx:bx+nw]
    aligned=_measure(a[u],b[v],g[u],k[v],(dx,dy))
    return aligned if aligned.passed else base
