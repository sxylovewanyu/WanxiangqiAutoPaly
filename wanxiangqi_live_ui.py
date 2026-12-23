
"""Slot-local foreground recognizers validated on the in-game practice drawer."""
from functools import lru_cache
from wanxiangqi.paths import ROOT as PROJECT_ROOT
import cv2
import numpy as np
from wanxiangqi.geometry import LocatedPoint

# Canonical 720x450; exclude changing portraits, game timer, and player data.
BOXES = {"close": (18,4,66,28), "tabs": (15,35,48,166), "title": (154,7,198,26)}
AUCTION_BOXES = {"left": (6,211,110,237), "right": (607,211,718,237),
                 "crest": (315,173,405,240)}
UPGRADE_PANEL_BOXES = {"icon": (184,127,252,197), "title": (181,195,250,216),
                       "track": (14,122,35,350)}
TALENT_DETAIL_BOXES = {"track": (16,118,33,350), "icon": (172,120,263,192),
                       "title": (196,209,246,234)}
BATTERY_DETAIL_BOXES = {'track': (16, 118, 33, 350), 'icon': (178, 127, 251, 195), 'title': (190, 215, 247, 237)}
PROTECTION_BOXES = {"body":(207,196,509,225), "x":(499,122,535,151),
                     "buttons":(194,268,525,302)}
ROOT = PROJECT_ROOT / "config/live_ui"

def gray_scene(view):
    src = np.asarray(view.convert("L"))
    return cv2.resize(src,(720,450),interpolation=cv2.INTER_AREA)

GROUPS = {"lineup": BOXES, "auction": AUCTION_BOXES, "upgrade_panel": UPGRADE_PANEL_BOXES, "protection": PROTECTION_BOXES, "talent_detail": TALENT_DETAIL_BOXES, "battery_detail": BATTERY_DETAIL_BOXES}

GROUPS.update({'gem_detail': {'track': (16, 118, 33, 350), 'icon': (178, 131, 255, 199), 'title': (188, 212, 248, 235)}, 'large_battery_detail': {'track': (16, 118, 33, 350), 'icon': (174, 130, 257, 196), 'title': (185, 214, 255, 237)}, 'mystery_detail': {'track': (16, 118, 33, 350), 'icon': (175, 129, 259, 195), 'title': (190, 214, 248, 237)}})

GROUPS["left_card_shell"] = {'rail': (16, 118, 33, 350), 'corner': (145, 104, 166, 125), 'base': (146, 293, 288, 309), 'right_edge': (276, 113, 294, 306), 'footer': (209, 286, 229, 304)}

GROUPS["left_equipment_shell"] = {'rail': (16, 118, 33, 350), 'badge': (153, 114, 180, 143), 'footer': (151, 290, 285, 307), 'corner': (146, 106, 168, 132)}

GROUPS["upper_five_cards"] = {'bl': (9, 188, 27, 207), 'br': (695, 190, 712, 209), 'seam1': (147, 5, 157, 38), 'seam2': (286, 5, 295, 24), 'seam3': (424, 5, 435, 27), 'seam4': (560, 5, 575, 26), 'hud': (656, 342, 682, 367)}

GROUPS["hero_inspect_prep"] = {'follow': (67, 317, 157, 343), 'card_bottom': (26, 185, 165, 205), 'bars': (30, 213, 129, 235), 'rank_strip': (28, 229, 161, 252)}

GROUPS["hero_inspect_battle"] = {'follow': (67, 317, 157, 343), 'card_bottom': (26, 185, 165, 205), 'bars': (30, 213, 129, 235), 'rank_strip': (28, 229, 161, 252)}

# Selected Adaptive Armor shows the same title on the talent and its reward,
# not two clickable choices. Match both titles plus the reward-card badge.
GROUPS["adaptive_armor_preview"] = {"left_title":(184,218,251,235),
                                    "right_title":(340,215,410,233),
                                    "reward_badge":(313,118,331,138)}

@lru_cache(maxsize=len(GROUPS))
def templates(group):
    boxes = GROUPS[group]
    return {name:cv2.imread(str(ROOT / f"{group}_{name}.png"),cv2.IMREAD_GRAYSCALE)
            for name in boxes}

def _score(view, group, work=None):
    if view.width < 320 or view.height < 180 or not 1.5 <= view.width/view.height <= 1.72:
        return {},{}
    if work is None:
        work = gray_scene(view)
    scores,points = {},{}
    boxes = GROUPS[group]
    for name,(x,y,X,Y) in boxes.items():
        templ=templates(group)[name]
        if templ is None:
            return {},{}
        u,v=max(0,x-5),max(0,y-5)
        values=cv2.matchTemplate(work[v:Y+5,u:X+5],templ,cv2.TM_CCOEFF_NORMED)
        _,score,_,(a,b)=cv2.minMaxLoc(values)
        scores[name] = score
        points[name] = ((u+a+(X-x)/2)/720,(v+b+(Y-y)/2)/450)
    return scores,points

def _matched_control(point,box):
    x,y=point
    l,t,r,b=box
    u=(r-l)/1440
    v=(b-t)/900
    return LocatedPoint(point,(x-u,y-v,x+u,y+v))


def lineup_close_point(view, work=None):
    scores,points=_score(view,"lineup",work)
    # X alone occurs on many pages. Require all three independent regions.
    if scores.get("close",0)>=.86 and scores.get("tabs",0)>=.78 and scores.get("title",0)>=.84:
        return _matched_control(points["close"],BOXES["close"])
    return None

def auction_curtain(view,work=None):
    scores,_=_score(view,"auction",work)
    sides = min(scores.get("left",0), scores.get("right",0))
    crest = scores.get("crest",0)
    # 幕布移动时两侧 AUCTION 会被裁掉一部分，要求中央徽记更清晰。
    return (sides >= .80 and crest >= .73) or (sides >= .57 and crest >= .92)

# 已校准的详情面板关闭区域。仅在对应面板的多处特征同时匹配后使用。
DETAIL_DISMISS = (.494, .094, .530, .121)
PREVIEW_DISMISS = (.501, .793, .539, .815)


def _upgrade_detail_point(view,work):
    upgrade,_ = _score(view,"upgrade_panel",work)
    if (upgrade.get("icon",0)>=.82 and upgrade.get("title",0)>=.86
            and upgrade.get("track",0)>=.80):
        return LocatedPoint((.512, .106), DETAIL_DISMISS)  # 实跑中确认此处空白可清除详情
    return None

def live_foreground(view,previous=None):
    if view.width<320 or view.height<180 or not 1.5<=view.width/view.height<=1.72:
        return None,None
    work=gray_scene(view)
    if auction_curtain(view,work):
        return "auction_curtain",None
    reward,_ = _score(view,"adaptive_armor_preview",work)
    if all(reward.get(name,0)>=floor for name,floor in
           (("left_title",.86),("right_title",.86),("reward_badge",.79))):
        return "talent_reward_detail", LocatedPoint((.512,.106), DETAIL_DISMISS)
    # 实跑路径：开局/载入后先拟合阵容，局内先拟合人口详情。若不命中则照常
    # 核对另一层。两者均保留原本三个独立裁切的硬性证据。
    lineup=("lineup",lineup_close_point)
    upgrade=("upgrade_detail",_upgrade_detail_point)
    order=(lineup,upgrade) if str(previous or "").startswith(("对局准备","局内·阵容预选")) else (upgrade,lineup)
    for name,find in order:
        point=find(view,work)
        if point is not None:
            return name,point
    # 识别卡框结构而非卡名：栏目轨道、左上角、下边、右边和页脚
    # 同时吻合才允许关闭。保留有不同边框的独立模板（如学识宝石）。
    shell,_ = _score(view,"left_card_shell",work)
    if all(shell.get(name,0) >= threshold for name,threshold in
           (("rail",.81),("corner",.91),("base",.79),("right_edge",.84),("footer",.88))):
        return "talent_detail", LocatedPoint((.512, .106), DETAIL_DISMISS)
    equipment,_ = _score(view,"left_equipment_shell",work)
    if all(equipment.get(name,0)>=floor for name,floor in
           (("rail",.91),("badge",.90),("footer",.91),("corner",.92))):
        return "talent_detail", LocatedPoint((.512, .106), DETAIL_DISMISS)
    for group in ("talent_detail", "battery_detail", "gem_detail",
                  "large_battery_detail", "mystery_detail"):
        scores,_ = _score(view,group,work)
        if (scores.get("track",0)>=.86 and scores.get("icon",0)>=.86
                and scores.get("title",0)>=.87):
            return "talent_detail", LocatedPoint((.512, .106), DETAIL_DISMISS)
    # 英雄资料栏：独立验证关注按钮、左侧卡底、生命/法力条、属性行。
    # 目标装备选择弹在相同棋子周围时先关整块资料，以免误点装备。
    for group in ("hero_inspect_prep","hero_inspect_battle"):
        inspect,_ = _score(view,group,work)
        if all(inspect.get(name,0)>=floor for name,floor in
               (("follow",.84),("card_bottom",.84),("bars",.85),("rank_strip",.85))):
            return "hero_inspect", LocatedPoint((.52, .108), DETAIL_DISMISS)
    # 只认牌列几何和底栏，不依赖卡名；排除进行中的拍卖和卡牌翻转。
    five,_ = _score(view,"upper_five_cards",work)
    if (all(five.get(name,0)>=.88 for name in ("bl","br","hud"))
            and sum(five.get(name,0)>=floor for name,floor in
                    (("seam1",.60),("seam2",.59),("seam3",.52),("seam4",.60))) >= 3):
        return "upper_five_cards", LocatedPoint((.52, .804), PREVIEW_DISMISS)
    return None,None

PROTECTION_CANCEL_BOX = (203, 274, 351, 300)

# Match the exact question, close symbol and Cancel glyphs as separate anchors.
# The button fill is deliberately not an input: both light and dark fills exist.
_PROTECTION_TEXT_LAYOUTS = {
    "wide": ({"body":(207,198,509,225),"x":(507,115,532,137),
              "cancel":(262,283,291,302)}, (203,279,351,310)),
    "narrow": ({"body":(207,196,509,225),"x":(499,122,535,151),
                "cancel":(263,278,292,295)}, PROTECTION_CANCEL_BOX),
}


@lru_cache(maxsize=2)
def _protection_text_templates(profile):
    regions,_ = _PROTECTION_TEXT_LAYOUTS[profile]
    return {name:cv2.imread(str(ROOT/f"protection_text_{profile}_{name}.png"),cv2.IMREAD_GRAYSCALE)
            for name in regions}


def _protection_text_cancel(view):
    # Shape and text are measured on normalized current-window pixels only.
    work = cv2.Laplacian(gray_scene(view),cv2.CV_32F)
    close_fallback = None
    for profile,(regions,cancel_box) in _PROTECTION_TEXT_LAYOUTS.items():
        locations={}
        scores={}
        template_set = _protection_text_templates(profile)
        for key,threshold in (("body",.80),("x",.74),("cancel",.78)):
            template=template_set[key]
            if template is None:
                break
            x,y,X,Y=regions[key]
            l,t=max(0,x-25),max(0,y-22)
            chip=work[t:Y+22,l:X+25]
            match=cv2.matchTemplate(chip,cv2.Laplacian(template,cv2.CV_32F),cv2.TM_CCOEFF_NORMED)
            _,score,_,(a,b)=cv2.minMaxLoc(match)
            # The dim narrow dialog can blend into the background. Relax only
            # the Cancel glyph when its exact question and close mark are strong.
            if (key == "cancel" and profile == "narrow"
                    and scores.get("body", 0) >= .94 and scores.get("x", 0) >= .93):
                threshold = .67
            if score < threshold:
                break
            scores[key]=score
            locations[key]=(l+a-x,t+b-y)
        # If Cancel is unclear, close only a positively identified dialog.
        if (close_fallback is None and scores.get("body", 0) >= .92
                and scores.get("x", 0) >= .91):
            ox,oy=locations["body"]
            dx,dy=locations["x"]
            l,t,r,b=regions["x"]
            cx,cy=(l+r+2*dx)/1440,(t+b+2*dy)/900
            if (max(abs(dx-ox),abs(dy-oy)) <= 8
                    and .68 <= cx <= .77 and .24 <= cy <= .36):
                close_fallback = _matched_control(
                    (cx,cy), ((l+r)//2-8,(t+b)//2-8,(l+r)//2+8,(t+b)//2+8)
                )
        if len(locations)!=3:
            continue
        ox,oy=locations["body"]
        if any(max(abs(dx-ox),abs(dy-oy))>10 for dx,dy in locations.values()):
            continue
        dx,dy=locations["cancel"]
        x,y,X,Y=cancel_box
        # No evidence from the right confirmation button may generate a target.
        if X+dx >= 360:
            continue
        return _matched_control(((x+X+2*dx)/1440,(y+Y+2*dy)/900),cancel_box)
    return close_fallback


def protection_cancel_point(view):
    if view.width < 320 or view.height < 180 or not 1.5 <= view.width/view.height <= 1.85:
        return None
    if (target:=_protection_cancel_legacy(view)) is not None:
        return target
    if (target:=_protection_text_cancel(view)) is not None:
        return target
    if (target:=_protection_direct_cancel(view)) is not None:
        return target
    return _protection_ocr_close(view)


def _protection_direct_cancel(view):
    # Direct route before generic scene conflict: prompt shape + close icon +
    # a co-located blue left pill and white right pill. Return only the left core.
    work=gray_scene(view)
    scores,points=_score(view,"protection",work)
    if scores.get("body",0)<.55 or scores.get("x",0)<.92:
        return None
    x,y=points["x"]
    if not (.69<=x<=.75 and .27<=y<=.34):
        return None
    rgb=cv2.resize(np.asarray(view.convert("RGB")),(720,450),interpolation=cv2.INTER_AREA)
    left=rgb[265:319,222:335].astype(np.int16)
    right=rgb[265:319,386:496].astype(np.int16)
    blue=((left[:,:,2]-left[:,:,0]>31)&(left[:,:,2]-left[:,:,1]>13)&(left[:,:,2]>113))
    white=(right.min(axis=2)>160)&(np.ptp(right,axis=2)<62)
    rows=np.flatnonzero((blue.mean(axis=1)>.73)&(white.mean(axis=1)>.77))
    if not rows.size:
        return None
    runs=np.split(rows,np.flatnonzero(np.diff(rows)>1)+1)
    band=max(runs,key=len)
    if not 15<=len(band)<=34:
        return None
    cy=(265+(float(band[0])+float(band[-1]))/2)/450
    if not .62<=cy<=.67:
        return None
    return _matched_control((.385,cy),(252,280,302,296))


@lru_cache(maxsize=32)
def _protection_prompt_text(size, pixels):
    from PIL import Image
    from wanxiangqi_reader import ocr_region

    patch = Image.frombytes("L",size,pixels)
    return ocr_region(patch,{"xywh":(0,0,1,1)},psm=7,scale=3)


def _protection_ocr_close(view):
    from wanxiangqi_lineups import ali_mode
    if ali_mode:
        return None
    # Only OCR a small title crop after the layout and close mark pass.
    # This path never clicks either bottom button.
    work=gray_scene(view)
    scores,points=_score(view,"protection",work)
    if (scores.get("body",0)<.55 or scores.get("x",0)<.90
            or scores.get("buttons",0)<.58):
        return None
    x,y=points["x"]
    if not (.69 <= x <= .75 and .27 <= y <= .34):
        return None
    patch=np.ascontiguousarray(work[197:229,204:518])
    try:
        text=_protection_prompt_text((patch.shape[1],patch.shape[0]),patch.tobytes())
    except (OSError,RuntimeError):
        return None
    plain="".join(c for c in text if c.isalnum())
    if "检测到您有未使用的积分保护卡是否使用" not in plain:
        return None
    return _matched_control((x,y),(509,128,525,144))


def _protection_cancel_legacy(view):
    if view.width<320 or view.height<180 or not 1.5<=view.width/view.height<=1.72:
        return None
    work=gray_scene(view)
    scores,points=_score(view,"protection",work)
    if (scores.get("body",0)>=.77 and scores.get("x",0)>=.79
            and scores.get("buttons",0)>=.72):
        l,t,r,b=PROTECTION_CANCEL_BOX
        left,top,right,bottom=PROTECTION_BOXES["buttons"]
        x,y=points["buttons"]
        return _matched_control((x+(l+r-left-right)/1440,y+(t+b-top-bottom)/900),
                                PROTECTION_CANCEL_BOX)
    # The right confirmation button can change appearance independently.
    # Match the prompt, the close X, and the LEFT cancel button; never use
    # a center derived from the confirmation button for the fallback.
    group=templates("protection")
    if any(group.get(n) is None for n in ("body","x","buttons")):
        return None
    bx,by,_,_=PROTECTION_BOXES["buttons"]
    l,t,r,b=PROTECTION_CANCEL_BOX
    left_button=group["buttons"][t-by:b-by,l-bx:r-bx]
    if not left_button.size:
        return None
    def locate(templ,box,pad):
        x,y,X,Y=box
        u,v=max(0,x-pad),max(0,y-pad)
        response=cv2.matchTemplate(work[v:Y+pad,u:X+pad],templ,cv2.TM_CCOEFF_NORMED)
        _,score,_,(a,b)=cv2.minMaxLoc(response)
        return score,(u+a-x,v+b-y)
    body,offset=locate(group["body"],PROTECTION_BOXES["body"],24)
    if body<.81:
        return None
    close,co=locate(group["x"],PROTECTION_BOXES["x"],28)
    cancel,ca=locate(left_button,PROTECTION_CANCEL_BOX,28)
    if (close<.80 or cancel<.71 or any(max(abs(x-a),abs(y-b))>13
                                         for x,y in (co,ca) for a,b in (offset,))):
        return None
    return _matched_control(((l+r+2*ca[0])/1440,(t+b+2*ca[1])/900),PROTECTION_CANCEL_BOX)
