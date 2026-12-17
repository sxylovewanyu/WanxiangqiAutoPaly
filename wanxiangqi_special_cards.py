"""Verified, scene-separated recognition for the versioned supplemental card atlas."""
from collections import defaultdict
from functools import lru_cache
import json
from wanxiangqi.paths import ROOT as PROJECT_ROOT
import re

import numpy as np
from PIL import Image

ROOT = PROJECT_ROOT / "图鉴/识别模板/专项牌面"
SHOP_SIZE = (262,364)
SHOP_NAME = (47,193,215,228)
ART = (.12,.15,.88,.45)
YAO_DEER_HAND = "神奇小鹿"
XIANGXIANG_PLAYER = "player-xiangxiang"
XIANGXIANG_HAND = "武器改造"
XIANGXIANG_MODES = frozenset({"炮击模式", "机枪模式", "狙击模式", "激光模式"})
# Base secret only: atlas-linked variants are choice cards, not hand cards.
_YAO_DEER_RECORD = {"key":"player-yaomei:live:deer", "name":YAO_DEER_HAND,
    "kind":"player_secret_hand", "player_id":"player-yaomei", "stage":"bench_card",
    "use_target_mode":"none", "bench":[], "exact_live_ocr_only":True}

def clean(s):
    # Keep digits and full names; punctuation variants are acceptable, but
    # prefixes, edit distance and substring matches are not.
    return re.sub(r"[\s·・•。．.]", "", str(s or ""))

@lru_cache(maxsize=1)
def records():
    try:
        d=json.loads((ROOT/"manifest.json").read_text())
        if d.get("schema_version")!=1 or d.get("patch")!="2.0.1.2":
            return ()
        return tuple(d["cards"])
    except (OSError,ValueError,KeyError,TypeError):
        return ()

def xiangxiang_role(row):
    """Classify only cards present in the versioned atlas, not guessed names."""
    if row.get("player_id") != XIANGXIANG_PLAYER:
        return None
    name, stage = row.get("name"), row.get("stage")
    if stage == "bench_card" and name == XIANGXIANG_HAND:
        return "secret_hand"
    if stage != "candidate_only":
        return None
    if name in XIANGXIANG_MODES:
        return "weapon_mode"
    return "tactic_option" if str(name).startswith("战术·") else "upgrade_option"


def public_meta(row):
    meta = {k:row.get(k) for k in ("key","raw_id","kind","fleeting","use_target_mode","player_id","stage")}
    role = xiangxiang_role(row)
    if role:
        meta["xiangxiang_role"] = role
        # OCR and atlas thumbnails are not live click proof.
        meta["auto_action_verified"] = False
    return meta

@lru_cache(maxsize=1)
def name_index():
    d=defaultdict(list)
    for r in records():d[clean(r["name"])].append(r)
    return d

def exact(name, scene):
    if scene=="bench" and clean(name)==YAO_DEER_HAND:
        return _YAO_DEER_RECORD.copy()
    found=name_index().get(clean(name),())
    if scene=="shop":
        found=[r for r in found if r["stage"]=="shop_effect"]
    elif scene=="bench":
        found=[r for r in found if r["stage"] in {"shop_effect","bench_card"}]
    elif scene=="xiangxiang_weapon_choice":
        found=[r for r in found if xiangxiang_role(r) in {"weapon_mode","tactic_option","upgrade_option"}]
    elif scene=="candidate":
        found=[r for r in found if xiangxiang_role(r)!="secret_hand"]
    elif scene=="yao_deer_choice":
        found=[r for r in found if r["stage"]=="candidate_only"
               and r.get("player_id")=="player-yaomei" and r["name"].startswith(YAO_DEER_HAND+"·")]
    return found[0] if len(found)==1 else None

def xiangxiang_candidate_group(options):
    """An exact, distinct row of choices; never an action or inferred hand card."""
    rows = [exact(option.get("text"), "xiangxiang_weapon_choice") for option in options]
    if len(rows) < 2 or any(row is None for row in rows):
        return None
    if len({row["key"] for row in rows}) != len(rows):
        return None
    return "xiangxiang_weapon_choice"


def vector(im,size):
    a=np.array(im.convert("L").resize(size),dtype=np.float32).ravel()
    a-=a.mean()
    n=float(np.linalg.norm(a))
    return a/max(n,1e-6)

def art_crop(im):
    w,h=im.size
    return im.crop(tuple(round(v*(w if i%2==0 else h)) for i,v in enumerate(ART)))

@lru_cache(maxsize=1)
def shop_bank():
    rows=[];titles=[];faces=[]
    for r in records():
        if r["stage"]!="shop_effect" or not r["shop_title"]:continue
        try:
            with Image.open(ROOT/r["shop_title"]) as im:t=vector(im,(112,27))
            with Image.open(ROOT/r["art"]) as im:a=vector(im,(32,23))
        except OSError:
            continue
        rows.append(r);titles.append(t);faces.append(a)
    return (rows,np.stack(titles),np.stack(faces)) if rows else (rows,None,None)

def shop(card, legacy_name=None, legacy_score=0):
    """Only shop effects may enter this pool. Require a distinct name + art."""
    rows,names,art=shop_bank()
    if not rows:return None
    if card.size!=SHOP_SIZE:card=card.resize(SHOP_SIZE,Image.LANCZOS)
    n=names@vector(card.crop(SHOP_NAME),(112,27))
    j=int(np.argmax(n)); score=float(n[j])
    runner=max((float(n[i]) for i,r in enumerate(rows) if i!=j),default=0)
    if score<.79 or score-runner<.047:return None
    row=rows[j]
    if legacy_name and legacy_name!=row["name"] and legacy_score>=.70 and score<legacy_score+.055:
        return None
    a=art@vector(art_crop(card),(32,23))
    if a[j]<.70 or a[j]<float(a.max())-.042:
        return None
    return row,score,float(a[j])

def _image_vec(path, fun):
    with Image.open(ROOT/path) as im:return fun(im)

def bench_bank(text_canvas, abin_vec):
    """Build once using the original game's title normalization."""
    units=[];names=[];arts=[]
    for row in records():
        if row["stage"] not in {"bench_card","shop_effect"}:continue
        variants=[(row["title"],None)]
        variants.extend((b["title"],b["card"]) for b in row["bench"])
        for title, card in variants:
            try:
                c=_image_vec(title,text_canvas)
                if c is None:continue
                a=_image_vec(card,lambda im:vector(im,(28,24))) if card else np.zeros(28*24,dtype=np.float32)
            except OSError:
                continue
            names.append(abin_vec(c));arts.append(a);units.append((row,bool(card)))
    if not names:
        return (),None,None
    return units,np.stack(names).astype(np.float32),np.stack(arts).astype(np.float32)

def bench_scores(card,strips,bank,text_canvas,abin_vec):
    units,names,arts=bank
    if not units:return []
    cue={}
    real={}
    # Tight title and a slightly higher second crop for title baseline shifts.
    for strip in strips:
        c=text_canvas(strip)
        if c is None:continue
        values=names@abin_vec(c).astype(np.float32)
        for i,(row,actual) in enumerate(units):
            k=row["key"]; val=float(values[i])
            if k not in cue or cue[k][1]<val:cue[k]=(row,val)
            if actual and val>=.72:real[i]=max(val,real.get(i,0))
    ordered=sorted(cue.values(),key=lambda q:-q[1])
    if not ordered:return []
    av=arts@vector(card,(28,24)) if real else None
    picked=[]
    other=ordered[1][1] if len(ordered)>1 else 0.
    for index,sim in real.items():
        row,actual=units[index]
        if sim>=.85 and ordered[0][0]["key"]==row["key"] and ordered[0][1]-other>=.065 and av[index]>=.86:
            picked.append((row,sim,float(av[index]),"实机名条+卡图"))
    if picked and len({q[0]["key"] for q in picked})==1:
        return sorted(picked,key=lambda q:-q[1])
    # These are only OCR hints, never name matches by themselves.
    return [(r,v,0.,"图鉴名条候选") for r,v in ordered[:6] if v>=.54]

def localized_ocr(strips, ocr):
    """Return a single exact eligible name only when wholly inside its slot."""
    imgs={str(i):im.resize((im.width*2,im.height*3),Image.LANCZOS) for i,im in strips.items()
          if im.width>=55 and im.height>=12}
    if not imgs:return {}
    result={}
    for k,texts in ocr(imgs,cjk_only=False,dedupe=False).items():
        good={}
        contradictory=False
        for name,x,w in texts:
            if w<=0 or x<.025 or x+w>.975:continue
            row=exact(name,"bench")
            if row:good[row["key"]]=row
            elif re.search(r"[\u3400-\u9fff]", str(name)):
                contradictory=True  # may be a split/occluded name or a tooltip
        if len(good)==1 and not contradictory:result[int(k)]=next(iter(good.values()))
    return result
