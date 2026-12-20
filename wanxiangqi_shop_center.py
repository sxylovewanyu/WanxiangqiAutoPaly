"""Fixed central portrait and vertical matching for unread shop cards."""
from functools import lru_cache
import json

import cv2
import numpy as np
from PIL import Image

import wanxiangqi_shop_verify as verify

SIZE=(404,564)
RECT=(135,188,269,329)
SIDE_RECTS=((0,188,135,329),(269,188,404,329))
GRID=(36,48)
ZONES=((4,4,32,19),(4,19,32,34),(4,33,32,43))
SHIFTS=tuple((x,y) for x in (0,-1,1,-2,2) for y in (0,-2,2,-4,4))
BIAS=np.array([(abs(x)+abs(y))*.003 for x,y in SHIFTS],dtype=np.float32)
KINDS={"英雄牌":"英雄","效果牌":"效果牌","装备牌":"装备牌"}
FACE_SIZE=(262,364)
FACE_ZONES=((36,40,114,144),(150,45,228,149))
FIXED_SCORE_MIN=.70
SLIDE_SCORE_MIN=.70
FACE_LIMIT=.74
FACE_SHIFT=10


def _vec(g,r,x=0,y=0):
    l,t,u,b=r
    v=g[t+y:b+y,l+x:u+x].reshape(-1,3).copy()
    v-=v.mean(axis=0,keepdims=True)
    v=v.ravel()
    return v/max(float(np.linalg.norm(v)),1e-6)


def _grid(im):
    return np.asarray(im.resize(GRID,Image.Resampling.BILINEAR),dtype=np.float32)


def _small(im,mode,size):
    return np.ascontiguousarray(np.asarray(im.convert(mode).resize(size,Image.Resampling.LANCZOS)))


def _edge(rgb):
    g=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    return np.stack((cv2.Sobel(g,cv2.CV_32F,1,0),cv2.Sobel(g,cv2.CV_32F,0,1)),axis=-1)


def _corr(a,b):
    return float(cv2.matchTemplate(a,b,cv2.TM_CCOEFF_NORMED)[0,0])


@lru_cache(maxsize=1)
def warm_templates():
    data=json.loads((verify.TEMPLATE_DIR/"manifest.json").read_text())
    entries=[]; mats=[[],[],[]]; portraits=[]
    for key in data["scenes"]["商店"]:
        meta=data["templates"][key]
        if meta["kind"]!="主卡" or meta["category"] not in KINDS:
            continue
        with Image.open(verify.TEMPLATE_DIR/data["assets"][meta["asset"]]["path"]) as im:
            piece=im.convert("RGB").resize(SIZE,Image.Resampling.LANCZOS).crop(RECT)
        entries.append((meta["name"],KINDS[meta["category"]]))
        grid=_grid(piece)
        for j,r in enumerate(ZONES):
            mats[j].append(_vec(grid,r))
        rgb=_small(piece,"RGB",(27,28))
        portraits.append((_small(piece,"L",(27,28)),rgb,_edge(rgb)))
    if len(entries)<2:
        return None
    return entries,tuple(np.stack(m) for m in mats),portraits


@lru_cache(maxsize=1)
def _side_templates():
    data = json.loads((verify.TEMPLATE_DIR / "manifest.json").read_text())
    labels = []
    columns = [[[], [], []], [[], [], []]]
    for key in data["scenes"]["商店"]:
        meta = data["templates"][key]
        if meta["kind"] != "主卡" or meta["category"] not in KINDS:
            continue
        with Image.open(verify.TEMPLATE_DIR / data["assets"][meta["asset"]]["path"]) as raw:
            card = raw.convert("RGB").resize(SIZE, Image.Resampling.LANCZOS)
        labels.append((meta["name"], KINDS[meta["category"]]))
        for rect, banks in zip(SIDE_RECTS, columns):
            grid = _grid(card.crop(rect))
            for zone, bank in zip(ZONES, banks):
                bank.append(_vec(grid, zone))
    return labels, tuple(tuple(np.stack(items) for items in side) for side in columns)


def _side_signals(card, banks):
    weights = (.47, .39, .14)
    out = []
    reliable = []
    for rect, bank in zip(SIDE_RECTS, banks):
        grid = _grid(card.crop(rect))
        zones = [
            matrix @ np.stack([_vec(grid, zone, x, y) for x, y in SHIFTS], axis=1)
            for matrix, zone in zip(bank, ZONES)
        ]
        out.append(sum(w * z for w, z in zip(weights, zones)))
        reliable.append((np.minimum(zones[0], zones[1]) >= .53) & (zones[2] >= .18))
    return out, reliable


def _side_rank(scores, allowed, labels, limit, gap):
    peaks = np.where(allowed, scores, -np.inf).max(axis=1)
    best = int(peaks.argmax())
    score = float(peaks[best])
    if score < limit:
        return None
    name, category = labels[best]
    different = [i for i, (label, _) in enumerate(labels) if label != name]
    if different and score - float(peaks[different].max()) < gap:
        return None
    return best, name, category, round(score, 4)


def _side_match(card, name_probe=None):
    try:
        labels, banks = _side_templates()
        if len(labels) < 2:
            return None
        (left, right), (left_ok, right_ok) = _side_signals(card, banks)
        # Compare both panels at the same x/y shift; no independent peak fusion.
        scores = .5 * (left + right)
        same_offset = (left >= .72) & (right >= .72) & left_ok & right_ok
        both = _side_rank(scores - BIAS, same_offset, labels, FIXED_SCORE_MIN, .10)
        if both:
            _, name, category, score = both
            return name, category, score, "左右固定补读"
        if name_probe is None:
            return None
        _, expected, _ = name_probe()
        if not expected:
            return None
        for region, values, valid in zip(("左侧", "右侧"), (left, right), (left_ok, right_ok)):
            single = _side_rank(values - BIAS, valid, labels, FIXED_SCORE_MIN, .10)
            if single and single[1] == expected and _checked_name(card, expected):
                return single[1], single[2], single[3], region + "固定补读+牌名"
    except (OSError, ValueError, KeyError, cv2.error):
        return None
    return None


def _checked_name(card,name):
    proof=verify.template_for(name)
    if not proof:
        return False
    w,h=card.size
    return verify.score_fresh(card.convert("RGB").tobytes(),(0,0,w,h),proof[0])>proof[1]


def _face_gray(card):
    return np.asarray(card.convert("L").resize(FACE_SIZE,Image.Resampling.BILINEAR))


@lru_cache(maxsize=1)
def _face_assets():
    data=json.loads((verify.TEMPLATE_DIR/"manifest.json").read_text())
    assets={}
    for key in data["scenes"]["商店"]:
        meta=data["templates"][key]
        if meta["kind"]=="主卡":
            assets.setdefault(meta["name"],[]).append(verify.TEMPLATE_DIR/data["assets"][meta["asset"]]["path"])
    return assets


@lru_cache(maxsize=128)
def _face_templates(name):
    patches=[]
    for path in _face_assets().get(name,()):
        with Image.open(path) as im:
            gray=_face_gray(im)
        candidate=tuple(gray[t:b,l:r] for l,t,r,b in FACE_ZONES)
        if all(np.std(x)>5 for x in candidate):
            patches.append(candidate)
    return tuple(patches)


def _best_common_face_offset(left, right):
    """Each matrix is indexed by the same translation of its own art patch."""
    joint = np.minimum(left, right)
    _, score, _, (x, y) = cv2.minMaxLoc(joint)
    return float(score), (x, y)


def _face_verified(card,name):
    """Both disjoint artwork regions must clear the threshold at one shared shift."""
    g=_face_gray(card); pad=FACE_SHIFT
    try:
        for candidate in _face_templates(name):
            left,right = (
                cv2.matchTemplate(g[t-pad:b+pad,l-pad:r+pad],ref,cv2.TM_CCOEFF_NORMED)
                for (l,t,r,b),ref in zip(FACE_ZONES,candidate)
            )
            score,_ = _best_common_face_offset(left,right)
            if score>=FACE_LIMIT:
                return True
    except (OSError,ValueError,KeyError,cv2.error):
        return False
    return False


def _back_route(card, raw, name, route, possible_back):
    if not possible_back or _checked_name(card,name):
        return route
    if _face_verified(raw,name):
        return route+"+双区卡面"
    return None


def accepts_fused(main_name, main_score, center_name, center_score):
    """Both sources must independently nominate the same identity."""
    return bool(main_name and main_name==center_name and main_score+center_score>1.0)


def _top_distinct(rows):
    seen = set()
    ranked = []
    for row in rows:
        if row[0] not in seen:
            ranked.append(row)
            seen.add(row[0])
            if len(ranked) == 3:
                break
    return tuple(ranked)


def _best_ranked_pair(combinations, rescue_guard=None):
    winners = {}
    for left, right, method in combinations:
        index = {row[0]: row for row in right}
        for a in left:
            b = index.get(a[0])
            hit = _pair_hit(a,b,method)
            if hit:
                if rescue_guard is not None and (a is not left[0] or b is not right[0]):
                    if not rescue_guard(a[0],left,right):
                        continue
                value = a[2] + b[2]
                if a[0] not in winners or value > winners[a[0]][0]:
                    winners[a[0]] = (value,hit)
    ordered = sorted(winners.values(),key=lambda row:-row[0])
    if not ordered or (len(ordered)>1 and abs(ordered[0][0]-ordered[1][0])<1e-9):
        return None
    return ordered[0][1]


def _fixed_evidence(card, entries, mats):
    grid = _grid(card.crop(RECT))
    zones = [m @ np.stack([_vec(grid,r,x,y) for x,y in SHIFTS],axis=1)
             for m,r in zip(mats,ZONES)]
    fused = .47*zones[0]+.39*zones[1]+.14*zones[2]-BIAS
    shifts = np.argmax(fused,axis=1)
    peaks = fused[np.arange(len(entries)),shifts]
    i,k = np.argsort(peaks)[-2:][::-1]
    j = shifts[i]
    a,b = round(float(peaks[i]),4),round(float(peaks[k]),4)
    art_ok = (min(round(float(zones[0][i,j]),4),round(float(zones[1][i,j]),4))>=.53
              and round(float(zones[2][i,j]),4)>=.18)
    ranked = _top_distinct((*entries[z],round(float(peaks[z]),4))
                           for z in np.argsort(-peaks,kind="stable"))
    return (*entries[i],a,b,art_ok,ranked)


def _pair_hit(first, second, method):
    if first is None or second is None:
        return None
    name, kind, score = first
    if accepts_fused(name,score,second[0],second[2]):
        return name, kind, max(score,second[2]), method
    return None


def match(card, name_probe=None, *, possible_back=False, fixed_only=False,
          skip_fixed=False, fixed_card=None, pair_fusion=True, ranked_probe=None, top_three=True):
    """Accept same-name pairs only for positive faces; never change the action ROI."""
    try:
        bank=warm_templates()
    except (OSError,ValueError,KeyError,cv2.error):
        return None
    if not bank:
        return None
    entries,mats,portraits=bank
    raw=card
    card=card.resize(SIZE,Image.Resampling.LANCZOS).convert("RGB")
    evidence=None
    main=None
    main_ranks=None

    def get_main():
        nonlocal main
        if main is None and name_probe is not None:
            kind, name, score = name_probe()
            main = name,kind,score
        return main

    def get_main_ranks():
        nonlocal main_ranks
        if main_ranks is None:
            if top_three and ranked_probe is not None:
                main_ranks=_top_distinct((name,kind,score) for kind,name,score in ranked_probe())
            else:
                top=get_main()
                main_ranks=(top,) if top is not None else ()
        return main_ranks

    def get_fixed_ranks():
        payload=get_fixed()
        return payload[5] if top_three and len(payload)>5 else (payload[:3],)

    def lower_rank_guard(name,left,right):
        # Lower ranks overlap on animation/background textures. One strong
        # first-ranked source with a clear lead can establish the candidate;
        # otherwise require independent same-name text or dual-region artwork.
        for ranks in (left,right):
            if ranks and ranks[0][0]==name and ranks[0][2]>=.62:
                if len(ranks)==1 or ranks[0][2]-ranks[1][2]>=.10:
                    return True
        return _checked_name(raw,name) or _face_verified(raw,name)

    def get_fixed():
        nonlocal evidence
        if evidence is None:
            sample = card if fixed_card is None else fixed_card.resize(
                SIZE, Image.Resampling.LANCZOS).convert("RGB")
            evidence = _fixed_evidence(sample,entries,mats)
        return evidence

    if not skip_fixed:
        name,kind,a,b,art_ok=get_fixed()[:5]
        if a>=FIXED_SCORE_MIN and a-b>=.10 and art_ok:
            route=_back_route(card,raw,name,"居中固定补读",possible_back)
            if route:
                return name,kind,a,route
        if not possible_back:
            if pair_fusion:
                hit=_best_ranked_pair(((get_fixed_ranks(),get_main_ranks(),
                                        "居中固定+首次牌名合分"),), lower_rank_guard)
                if hit:
                    return hit
            elif (a-b>=.10 and art_ok
                  and _pair_hit((name,kind,a),get_main(),"居中同名合分")
                  and _checked_name(card,name)):
                return name,kind,a,"居中同名合分"
            side=_side_match(card,name_probe)
            if side:
                return side
    if fixed_only:
        return None
    strip=card.crop((RECT[0],0,RECT[2],SIZE[1]))
    gray=_small(strip,"L",(27,112)); rgb=_small(strip,"RGB",(27,112))
    near=[]
    for i,(g,_,_) in enumerate(portraits):
        scores=cv2.matchTemplate(gray,g,cv2.TM_CCOEFF_NORMED).ravel()
        y=int(np.argmax(scores[25:52]))+25
        near.append((float(scores[y]),i,y))
    rich=[]
    for s,i,y in sorted(near,reverse=True)[:8]:
        window=rgb[y:y+28]
        _,ref,edge=portraits[i]
        e=_corr(_edge(window),edge)
        rich.append((round(.55*s+.32*_corr(window,ref)+.13*e,4),round(e,4),i))
    rich.sort(key=lambda r:-r[0])
    if len(rich)<2:
        return None
    (score,e,i), (runner,_,_)=rich[:2]
    name,kind=entries[i]
    if score>=SLIDE_SCORE_MIN and score-runner>=.07 and e>=.30:
        route=_back_route(card,raw,name,"居中纵滑补读",possible_back)
        if route:
            return name,kind,score,route
    # Flat/revealing slivers can give two correlated art hits on the same
    # wrong name. Require some actual edge evidence, or independent text.
    if pair_fusion and not possible_back:
        if top_three:
            # Edge evidence belongs to each sliding candidate, not just the top one.
            ordered_slide=_top_distinct((*entries[idx],quality,edge)
                                        for quality,edge,idx in rich)
            # Keep the candidate list unchanged for ranking; filter only for acceptance.
            slide_candidates=tuple(row[:3] for row in ordered_slide
                                   if row[3]>=.18 or _checked_name(raw,row[0]))
            hit=_best_ranked_pair((
                (slide_candidates,get_main_ranks(),"居中纵滑+首次牌名合分"),
                (slide_candidates,get_fixed_ranks(),"居中固定+纵滑合分"),
            ), lower_rank_guard)
            if hit:
                return hit
        else:
            slide=(name,kind,score)
            hit=(_pair_hit(slide,get_main(),"居中纵滑+首次牌名合分")
                 or _pair_hit(slide,get_fixed()[:3],"居中固定+纵滑合分"))
            if hit and (e >= .18 or _checked_name(raw,name)):
                return hit
    return None
