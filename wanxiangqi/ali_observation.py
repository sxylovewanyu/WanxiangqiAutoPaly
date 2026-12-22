"""Read-only visual evidence for Ali’s Maple panel and cards."""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

MAPLE_STATE = "局内·阿离枫舞强化"
MAPLE_OPTIONS = ("斗转星移", "瞬步无影", "踏叶摘星")
MAPLE_PREFERRED = "踏叶摘星"
MAPLE_REBIRTH_OPTIONS = ("枫佑永驻", "有叶新生", "红枫疾舞")
MAPLE_SPIRIT_OPTIONS = ("红叶染锋", "层林遮影", "枫灵涌动")
MAPLE_POSITIONAL_OPTIONS = ("第1项", "第2项", "第3项")
MAPLE_RIGHT_TITLE = (.720, .196, .840, .249)
MAPLE_RIGHT_POINT = (.780, .222)

REFERENCE_SIZE = (2210, 1384)
MAPLE_PATCHES = ((.187,.076,.254,.166),(.476,.082,.544,.169),(.741,.072,.815,.165))
# The three repeated 枫舞强化 labels identify the panel, independently of its options.
MAPLE_FOOTERS = ((.188,.468,.249,.494),(.469,.468,.531,.494),(.749,.468,.812,.494))
def _rect(box, size):
    w,h=size
    return tuple(round(v*s) for v,s in zip(box,(w,h,w,h)))

def _patch(image, box, margin=0):
    x,y,X,Y=_rect(box,image.size)
    return np.asarray(image.crop((x-margin,y-margin,X+margin,Y+margin)).convert("L"))

@lru_cache(maxsize=1)
def _refs():
    path=Path(__file__).with_name("ali_observation_refs.npz")
    with np.load(path, allow_pickle=False) as data:
        return dict(data)

def _normalized(view):
    if abs(view.width / max(view.height,1) - 1.597) > .065:
        return None
    return view if view.size==REFERENCE_SIZE else view.resize(REFERENCE_SIZE)

def _scores(view, boxes, prefix, margin):
    normalized=_normalized(view)
    if normalized is None:
        return ()
    try:
        refs=_refs()
        return tuple(float(cv2.matchTemplate(_patch(normalized,b,margin),refs[f"{prefix}{i}"],
                                            cv2.TM_CCOEFF_NORMED).max())
                     for i,b in enumerate(boxes))
    except (OSError, ValueError, KeyError, cv2.error):
        return ()

def _maple_gold_columns(view):
    for box in MAPLE_PATCHES:
        chip=np.asarray(view.crop(_rect(box,view.size)).convert("RGB")).astype(np.int16)
        if not chip.size:
            return False
        r,g,b=chip.transpose(2,0,1)
        if float(((r>=165)&(g>=132)&(r-b>=38)&(g-b>=25)).mean()) < .075:
            return False
    return True


def maple_layout_verified(view):
    """Three aligned footer labels and three gold columns, even for a new set."""
    if not _maple_gold_columns(view):
        return False
    scores = _scores(view,MAPLE_FOOTERS,"maple_footer",8)
    return len(scores)==3 and min(scores)>=.84


def maple_choices(view):
    """Recognize the panel by its structure; icon variants supply labels for logs."""
    if not _maple_gold_columns(view):
        return ()
    for prefix, choices in (("maple",MAPLE_OPTIONS), ("maple_rebirth",MAPLE_REBIRTH_OPTIONS),
                            ("maple_spirit",MAPLE_SPIRIT_OPTIONS)):
        scores=_scores(view,MAPLE_PATCHES,prefix,12)
        if len(scores)==3 and min(scores)>=.77:
            return choices
    return MAPLE_POSITIONAL_OPTIONS if maple_layout_verified(view) else ()


def maple_click_target(view, read_titles):
    """Select the third physical option on a confirmed, dedicated Maple overlay."""
    choices = maple_choices(view)
    if len(choices) != 3:
        return None
    if maple_layout_verified(view):
        return MAPLE_RIGHT_POINT, MAPLE_RIGHT_TITLE
    # Older, icon-only captures keep their existing variant-specific checks.
    if choices == MAPLE_REBIRTH_OPTIONS:
        scores = _scores(view, MAPLE_PATCHES, "maple_rebirth", 12)
        return (MAPLE_RIGHT_POINT, MAPLE_RIGHT_TITLE) if len(scores)==3 and min(scores)>=.85 else None
    title=view.crop(_rect(MAPLE_RIGHT_TITLE,view.size))
    title=title.resize((title.width*2,title.height*2))
    try:
        readings=read_titles({"maple_right":title},cjk_only=True,dedupe=True).get("maple_right",())
    except (TypeError, ValueError, OSError, RuntimeError):
        return None
    names=["".join(str(row[0]).split()) for row in readings if row]
    if names.count(choices[2])!=1:
        return None
    return MAPLE_RIGHT_POINT, MAPLE_RIGHT_TITLE

def visible_coin_names(view, read_titles):
    """Two bottom-title crops for a reminder only; never returns a drag target."""
    if _normalized(view) is None:
        return ()
    boxes = ((.27,.957,.88,.997),(.27,.961,.88,.997))
    crops = {}
    for idx, box in enumerate(boxes):
        crop=view.crop(_rect(box,view.size))
        crops[str(idx)]=crop.resize((crop.width*2,crop.height*2))
    try:
        result=read_titles(crops,cjk_only=True,dedupe=True)
    except (TypeError, ValueError, OSError, RuntimeError):
        return ()
    def labels(key):
        return {"".join(str(r[0]).split()) for r in result.get(key,()) if r}
    common=labels("0") & labels("1")
    return tuple(n for n in ("古币","精致古币","破损古币") if n in common)


@lru_cache(maxsize=1)
def _live_refs():
    with np.load(Path(__file__).with_name("ali_live_refs.npz")) as data:
        return dict(data)


def heluo_banned(view):
    if not hasattr(view, "crop"):
        return False
    ref = _live_refs()["ban"]
    band = _patch(view, (.64, .002, .74, .057))
    band = cv2.resize(band, (246, 85))
    return cv2.matchTemplate(band, ref, cv2.TM_CCOEFF_NORMED).max() >= .85


def maple_identity(view, item):
    """Identify the leftmost full-size Maple card across its lighting variants."""
    if (item.get("index") != 1 or item.get("occluded") or item.get("target_stale")
            or item.get("name") not in (None, "", "未识别", "枫叶舞")
            or (item.get("display_ratio") or 0) < .91):
        return False
    box = item.get("bbox_xyxy_normalized")
    if not box or len(box) != 4 or box[1] < .84 or box[3] < .98 or box[0] >= box[2]:
        return False
    crop = cv2.resize(_patch(view, box), (190, 175))
    for key in ("skill", "skill_alt"):
        ref = _live_refs()[key]
        scores = []
        for x,y,X,Y in ((45,24,143,120),(53,138,140,163)):
            score = cv2.matchTemplate(crop, ref[y:Y,x:X], cv2.TM_CCOEFF_NORMED)
            scores.append(float(score[y-8:y+9,x-8:x+9].max()))
        icon,title = scores
        # On darker frames the unchanged title is strong while the emblem
        # loses some contrast. Both still need to match the same reference.
        if (icon >= .80 and title >= .80) or (icon >= .73 and title >= .90):
            return True
    return False


def maple_hand(view, item):
    """Verified Maple identity plus existing action eligibility."""
    if item.get("disabled") and str((item.get("special_card") or {}).get("raw_id")) != "92099":
        return False
    return maple_identity(view,item)


@lru_cache(maxsize=1)
def _yuanfang_field_ref():
    return cv2.imread(str(Path(__file__).with_name("ali_yuanfang_field_ref.png")),cv2.IMREAD_COLOR)


def yuanfang_field_portrait(view):
    """Return a unique live match to Yuanfang's in-board circular portrait."""
    box = (.258,.346,.749,.724)
    if abs(view.width / max(1,view.height) - 1.597) > .06:
        return None
    ref = _yuanfang_field_ref()
    if ref is None:
        return None
    chip = view.crop(_rect(box,view.size)).convert("RGB")
    normalized_size=(round(REFERENCE_SIZE[0]*(box[2]-box[0])),round(REFERENCE_SIZE[1]*(box[3]-box[1])))
    bgr=cv2.cvtColor(np.asarray(chip.resize(normalized_size)),cv2.COLOR_RGB2BGR)
    scores=cv2.matchTemplate(bgr,ref,cv2.TM_CCOEFF_NORMED)
    _, top, _, (x,y)=cv2.minMaxLoc(scores)
    if top < .82:
        return None
    rr=round(ref.shape[0]*.75)
    scores[max(0,y-rr):y+rr+1,max(0,x-rr):x+rr+1] = -1
    if top - float(scores.max()) < .10:
        return None
    return (box[0]+(x+ref.shape[1]/2)/REFERENCE_SIZE[0],
            box[1]+(y+ref.shape[0]/2)/REFERENCE_SIZE[1])

BASE_FIELD_CAPACITY = {1:5, 2:5, 3:6, 4:6, 5:7, 6:7}


def field_capacity_reached(view):
    """Positive-only match of the two population glyphs; no OCR or numeric result."""
    w,h=view.size
    if not 1.55 <= w/h <= 1.64:
        return False
    crop=view.crop(tuple(round(v*d) for v,d in zip((.630,.350,.708,.387),(w,h,w,h))))
    rgb=np.asarray(crop.convert("RGB").resize((172,51))).astype(np.int16)
    r,g,b=np.moveaxis(rgb,-1,0)
    green=(g-r>=19)&(g-b>=10)&(g>=95)
    def glyph(mask,min_width,max_width):
        _,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8))
        found=[]
        for i,(x,y,ww,hh,area) in enumerate(stats[1:],1):
            if (min_width<=ww<=max_width and 31<=hh<=44 and area>=230
                    and x>0 and x+ww<mask.shape[1] and y>0 and y+hh<mask.shape[0]):
                found.append((labels[y:y+hh,x:x+ww]==i,y,ww,hh))
        return found[0] if len(found)==1 else None
    # Full indicators on real preparation frames are often neutral grey.
    # Require two equal glyphs AND the separate pawn, not grey colour alone.
    neutral=(rgb.max(axis=2)-rgb.min(axis=2))<=24
    grey_light=neutral&(rgb.min(axis=2)>=152)
    grey_dark=neutral&(rgb.min(axis=2)>=163)
    grey_agreement=0
    for ink in (green,grey_light,grey_dark):
        left=glyph(ink[:,:44],10,41)
        right=glyph(ink[:,66:113],10,41)
        pawn=glyph(ink[:,117:],35,52)
        if left is None or right is None or pawn is None:
            continue
        l,ly,lw,lh=left
        r,ry,rw,rh=right
        if abs(ly-ry)>2 or abs(lw-rw)>2 or abs(lh-rh)>2:
            continue
        a=cv2.resize(l.astype(np.uint8),(32,40),interpolation=cv2.INTER_NEAREST)
        b=cv2.resize(r.astype(np.uint8),(32,40),interpolation=cv2.INTER_NEAREST)
        padded=np.pad(b,1)
        score=max(
            np.count_nonzero(a & padded[y:y+40,x:x+32]) /
            np.count_nonzero(a | padded[y:y+40,x:x+32])
            for y in range(3) for x in range(3)
        )
        if score>=.90:
            if ink is green:
                return True
            grey_agreement+=1
    return grey_agreement==2
