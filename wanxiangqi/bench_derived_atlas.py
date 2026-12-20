"""Scoped fallback for verified S2 talent-derived cards on the bench."""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image
from wanxiangqi import bench_left_atlas as half

BANK_DIR = '备战派生58'
METHOD = 'S2派生牌名+左半宽'
TITLE_MIN, TITLE_GAP = .75, .03
ART_MIN, ART_MARGIN = .70, .08


@lru_cache(maxsize=4)
def template_rows(root):
    """Return only initialized, version-pinned assets for the main bench bank."""
    base = Path(root) / BANK_DIR
    try:
        manifest = json.loads((base/'manifest.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        return ()
    if (manifest.get('dataset'),manifest.get('scene')) != ('s2-live-20261210','备战席位'):
        raise ValueError('unexpected derived-bench template bank')
    return tuple(row for row in manifest['items'] if row['state']=='已初始化')


@lru_cache(maxsize=4)
def bank(root, text_canvas, abin_vec):
    base = Path(root) / BANK_DIR
    rows, titles, feat = [], [], [[], []]
    for row in template_rows(root):
        with Image.open(base/row['title']) as strip:
            canvas = text_canvas(strip)
        if canvas is None:
            continue
        with Image.open(base/row['art']) as image:
            rgb=image.convert('RGB')
        w,h=rgb.size
        first_end=round(h*70/141)
        rows.append(row)
        titles.append(abin_vec(canvas))
        for bucket, bounds in zip(feat, ((0,0,w,first_end), (0,first_end,w,h))):
            bucket.append(half._feature(rgb.crop(bounds)))
    if not rows:
        return (),None,()
    return tuple(rows),np.stack(titles).astype(np.float32),tuple(half._unit(np.asarray(v)) for v in feat)


def evidence(image, box, full_width, strip, root, text_canvas, abin_vec, *, weak=False):
    x,y,r,b=box
    h=b-y
    if full_width<=0 or r-x<round(full_width/2) or not .64<=h/full_width<=1.5:
        return None
    canvas=text_canvas(strip)
    if canvas is None:
        return None
    rows,titles,matrices=bank(root,text_canvas,abin_vec)
    if not rows:
        return None
    raw=titles @ abin_vec(canvas).astype(np.float32)
    ii=int(raw.argmax())
    score=float(raw[ii])
    runner=max((float(z) for j,z in enumerate(raw) if rows[j]['name']!=rows[ii]['name']),default=-1)
    if not weak and (score<TITLE_MIN or score-runner<TITLE_GAP):
        return None
    raw_bands=half._unit(np.asarray([
        half._feature(image.crop((x+round(l*full_width),y+round(t*h),x+round(rr*full_width),y+round(bb*h))))
        for l,t,rr,bb in half._bands(half.HALF)
    ]))
    scores=np.stack([mat @ v for mat,v in zip(matrices,raw_bands)])
    average=scores.mean(axis=0)
    if rows[int(average.argmax())]['name'] != rows[ii]['name']:
        return None
    rank_gap=float(average[ii])-max((float(z) for j,z in enumerate(average) if rows[j]['name']!=rows[ii]['name']),default=-1)
    return (rows[ii]['name'], score, float(average[ii]), score-runner,
            float(scores[:,ii].min()), rank_gap)


def match(image, box, full_width, strip, root, text_canvas, abin_vec):
    hit=evidence(image,box,full_width,strip,root,text_canvas,abin_vec)
    if hit is None:return None
    name,title,art,title_gap,weakest,art_gap=hit
    if weakest < ART_MIN or not half.passes_art_margin(art, art_gap, ART_MARGIN): return None
    return name,min(title,art)
