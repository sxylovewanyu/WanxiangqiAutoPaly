"""Calibrated target extents, always normalized XYXY in the source game view."""
from __future__ import annotations

from functools import lru_cache
from wanxiangqi.paths import ROOT as PROJECT_ROOT

import cv2
import numpy as np
from PIL import Image

import wanxiangqi_frame_guard as fg
from wanxiangqi_scene_bridge import ali_prep_action_phase
from wanxiangqi_shop_verify import NAME_BOX, PRICE_BOX, subbox


def targets(frame):
    """Frame-local action targets, keyed by slot or semantic control ID."""
    view = getattr(frame, "view", frame)
    registry = getattr(view, "_wxq_targets", None)
    if registry is None:
        registry = {}
        if view is not None and hasattr(view,"__dict__"):
            view._wxq_targets = registry
    return registry


def publish(frame, target_id, bbox, *, label="", point=None, actionable=True):
    box = fg.xyxy(bbox)
    if box is None or (point is not None and not fg.contains(box, point)):
        return None
    entry = {"id": target_id, "bbox": box, "label": label,
             "actionable": bool(actionable)}
    if point is not None:
        entry["point"] = fg.LocatedPoint(point, box)
    targets(frame)[target_id] = entry
    return entry


def is_shop_purchase(frame, label, bbox, *, require_title=True):
    box = fg.xyxy(bbox)
    if not label.startswith("购买 ") or box is None:
        return False
    matches = [item for key,item in targets(frame).items()
               if key.startswith("shop.") and (item.get("shop_profile") if require_title
                                                  else item.get("recognized_shop_slot"))
               and item["actionable"] and item["bbox"] == box
               and item["label"] == label.removeprefix("购买 ")]
    return len(matches) == 1


def register_dispatch(frame,label,point,bbox):
    box=fg.xyxy(bbox)
    if box is None:
        return
    if any(e["bbox"] == box and not e["actionable"] for e in targets(frame).values()):
        raise fg.ActionCancelled("帧验证取消：识别目标仅供观察或尚未确认")
    # Specialized readers may resolve targets on demand on this same screenshot.
    # Do not duplicate, relabel, or promote a card/control already in the registry.
    if any(e["bbox"] == box for e in targets(frame).values()):
        return
    publish(frame,button_id(label),box,label=label,point=point)


def publish_cards(frame, group, cards):
    for i, card in enumerate(cards, 1):
        key = card.get("slot") if group == "shop" else card.get("identify_index")
        target_id = f"{group}.{key if key is not None else i}"
        box = fg.xyxy(card.get("bbox_xyxy_normalized")) or fg.from_xywh(card.get("bbox"))
        if box is None:
            continue
        name = str(card.get("match_name") or card.get("name") or card.get("text") or "")
        card["target_id"] = target_id
        card["bbox_xyxy_normalized"] = box
        centre = card.get("centre")
        if isinstance(centre, tuple) and len(centre) == 2 and fg.contains(box, centre):
            card["centre"] = fg.LocatedPoint(centre, box)
        target = publish(frame, target_id, box, label=name,
                         actionable=bool(name) and not card.get("target_stale")
                         and card.get("kind") != "牌背")
        if group == "shop" and target and target["actionable"]:
            target["recognized_shop_slot"] = type(key) is int and 1 <= key <= 4
            label_box = fg.xyxy(card.get("name_bbox_xyxy_normalized"))
            calibrated = subbox(box, NAME_BOX)
            if label_box and all(abs(x-y) < .001 for x,y in zip(label_box, calibrated)):
                price_box = subbox(box, PRICE_BOX)
                card["price_bbox_xyxy_normalized"] = price_box
                target.update(shop_profile=True, name_bbox=label_box, price_bbox=price_box)
    return cards


_BUTTON_IDS = {"展开商店":"shop.expand","收起商店":"shop.collapse","刷新商店":"shop.refresh",
    "锁定商店":"shop.lock","解锁商店":"shop.unlock","继续游戏":"game.resume","返回游戏":"game.resume",
    "现在退出":"match.exit","立即结算":"match.exit","立即结算/现在退出":"match.exit",
    "现在退出/立即结算":"match.exit","退出游戏":"game.exit","提前退出":"match.team_exit",
    "继续观战":"match.spectate","再来一局":"match.replay","下一步":"screen.next",
    "关闭阵容预选面板":"popup.close_lineup","取消使用积分保护卡":"popup.close_protection"}


def button_id(label):
    label = str(label)
    for prefix, key in (("升级","player.upgrade"),("出价","auction.bid"),
                        ("开战","round.fight"),("准备","round.ready"),
                        ("取消准备","round.cancel_ready")):
        if label.startswith(prefix):
            return key
    return _BUTTON_IDS.get(label, f"button.{label}")


def shop_toggle_bbox(view,config):
    """Visible circular energy/shop control in the verified narrow board HUD."""
    if view is not None and 1.55<=view.width/max(1,view.height)<=1.66:
        return (.892,.856,.971,.980)
    return configured(config,"regions","shop","expand_button")


def next_pill(view, hint):
    """Find the whole light 'next' capsule near the recognized right-side text."""
    if view is None or hint is None:
        return None
    w,h=view.size
    l,t,r,b=fg.pixel_box(view.size,(.77,.80,.999,.985))
    hsv=cv2.cvtColor(np.asarray(view.crop((l,t,r,b)).convert("RGB")),cv2.COLOR_RGB2HSV)
    plane=((hsv[:,:,2]>=174)&(hsv[:,:,1]<=105)).astype(np.uint8)
    plane=cv2.morphologyEx(plane,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
    contours,_=cv2.findContours(plane,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    boxes=[]
    for c in contours:
        x,y,ww,hh=cv2.boundingRect(c)
        if not (.09*w<=ww<=.19*w and .029*h<=hh<=.093*h
                and 2.3<=ww/hh<=6.5 and cv2.contourArea(c)>=.72*ww*hh):
            continue
        center=((l+x+ww/2)/w,(t+y+hh/2)/h)
        if abs(center[0]-hint[0])>.047 or abs(center[1]-hint[1])>.047:
            continue
        box=(max(0,l+x-1)/w,max(0,t+y-1)/h,min(w,l+x+ww+1)/w,min(h,t+y+hh+1)/h)
        boxes.append((abs(center[0]-hint[0])+abs(center[1]-hint[1]),fg.LocatedPoint(center,box)))
    return min(boxes,key=lambda item:item[0])[1] if boxes else None


def text_target(view, crop, origin, rel_left, rel_width):
    """OCR 提供横向文字位置，亮字行给出纵向线索，实际控件边界由轮廓确定。"""
    if rel_width <= 0:
        return None
    left, top = origin
    x0 = max(0, int((rel_left-.015)*crop.width))
    x1 = min(crop.width, int(np.ceil((rel_left+rel_width+.015)*crop.width)))
    if x1 <= x0:
        return None
    lum = np.asarray(crop.convert("L"))
    rows = (lum[:, x0:x1] > 150).sum(axis=1).astype(np.float32)
    if not rows.any():
        return None
    windows = np.convolve(rows, np.ones(max(4, min(14, crop.height//16))), mode="same")
    best = int(np.argmax(windows))
    start = max(0, best-8)
    anchored = np.flatnonzero(rows[start:best+9] > 0)
    yy = top + (start + float(anchored.mean()) if len(anchored) else best)
    xx = left + (rel_left + rel_width/2)*crop.width
    point = (xx/view.width, yy/view.height)
    box = text_control_bbox(view, point, rel_width*crop.width/view.width)
    return fg.LocatedPoint(point, box)


def text_control_bbox(view, point, text_width=0):
    """Measure the backing control around a recognized label, not its glyphs."""
    x,y = point
    w,h = view.size
    l,t,r,b = fg.pixel_box(view.size,(max(0,x-.19),max(0,y-.07),min(1,x+.19),min(1,y+.07)))
    crop = np.asarray(view.crop((l,t,r,b)).convert("RGB"))
    hsv = cv2.cvtColor(crop, cv2.COLOR_RGB2HSV)
    candidates = []
    for mask in ((hsv[:,:,1]>45)&(hsv[:,:,2]>65), (hsv[:,:,1]>80)&(hsv[:,:,2]>105)):
        plane = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5,5),np.uint8))
        contours,_ = cv2.findContours(plane,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            a,c,ww,hh = cv2.boundingRect(contour)
            xx,yy = x*w-l,y*h-t
            if not (a>0 and c>0 and a+ww<r-l and c+hh<b-t
                    and max(.06,text_width*1.04)*w <= ww <= .29*w
                    and .022*h <= hh <= .12*h and a<xx<a+ww and c<yy<c+hh
                    and abs(xx-a-ww/2)<ww*.22 and abs(yy-c-hh/2)<hh*.33
                    and cv2.contourArea(contour) >= .64*ww*hh):
                continue
            candidates.append(((l+a)/w,(t+c)/h,(l+a+ww)/w,(t+c+hh)/h))
    return max(candidates, key=lambda q:(q[2]-q[0])*(q[3]-q[1]),default=None)


def publish_scene(frame, config, *, shop_visible=False):
    screen = getattr(frame,"screen",None) or {}
    for label,point in screen.get("observed_controls",{}).items():
        publish(frame,button_id(label),getattr(point,"bbox",None),label=label,point=point,
                actionable=label in {"继续游戏","返回游戏"})
    if screen.get("click") is not None:
        p=screen["click"]
        label=screen.get("label") or screen.get("name") or ""
        box=button(frame,p,label,config)
        if box is not None:
            screen["action_bbox"]=box
            screen["target_id"]=button_id(label)
    rule=getattr(frame,"rule",None)
    p=getattr(rule,"watch_point",None)
    if p is not None and screen:
        publish(frame,"match.spectate",getattr(p,"bbox",None),
                point=p,label="继续观战",actionable=False)
    if screen or shop_visible is None or getattr(frame, "state", None) not in {"备战","战斗"}:
        return
    for key in ("shop.expand","shop.collapse","shop.refresh","shop.lock","shop.unlock"):
        targets(frame).pop(key,None)
    action = "收起商店" if shop_visible else "展开商店"
    for label, field in ((action,"expand_button"),("刷新商店","refresh_button"),
                         ("解锁商店" if getattr(rule,"shop_locked",False) else "锁定商店","toggle_button")):
        if field=="expand_button" or shop_visible:
            box=(shop_toggle_bbox(getattr(frame,"view",None),config) if field=="expand_button"
                 else configured(config,"regions","shop",field))
            if box is not None:
                l,t,r,b=box
                publish(frame,button_id(label),box,point=((l+r)/2,(t+b)/2),label=label)



def target_center(box):
    l, t, r, b = box
    return fg.LocatedPoint(((l + r) / 2, (t + b) / 2), box)


def shop_toggle_target(frame, config, *, opened, ali_mode=False):
    """Return the toggle published for this exact frame and visible state."""
    if getattr(frame, "screen", None) or getattr(frame, "state", None) not in {"备战", "战斗"}:
        return None
    if getattr(frame, "scene_hold", False) or getattr(getattr(frame, "rule", None), "selection_kind", None):
        return None
    vote = getattr(frame, "visual_vote", {}) or {}
    if (vote.get("direct_hud_phase") is True
            and getattr(getattr(frame,"rule",None),"shop_open",None) is not opened):
        return None  # unknown is not permission to toggle a possibly open shop
    context = vote.get("board_context") or {}
    legacy = context.get("confirmed") or vote.get("prep_controls_verified")
    if not legacy:
        # Ali prep is sufficient for the phase, but not for guessing a button.
        # Require evidence of the energy control on this frame separately.
        combat_shop = (getattr(frame,"state",None)=="战斗"
                       and vote.get("combat_shop_verified") is True
                       and vote.get("ali_hud_verified") is True
                       and getattr(getattr(frame,"rule",None),"shop_open",None) is opened)
        if (not ali_mode or not (ali_prep_action_phase(frame) or combat_shop)
                or not ("board_energy" in (context.get("matched") or ())
                        or "board_energy" in (vote.get("matched") or ())
                        or type(getattr(frame, "_board_energy", None)) is int)):
            return None
    key = "shop.collapse" if opened else "shop.expand"
    found = targets(frame).get(key)
    if found is None:
        publish_scene(frame, config, shop_visible=opened)
        found = targets(frame).get(key)
    return found if found and found["actionable"] else None


def card_bounds(card):
    """Return the full detected card, not the title OCR crop."""
    if card.get("target_stale"):
        return None
    return fg.xyxy(card.get("bbox_xyxy_normalized")) or fg.from_xywh(card.get("bbox"))


def configured(config,*keys):
    node=config
    try:
        for key in keys:node=node[key]
        return fg.from_xywh(node["xywh"])
    except (TypeError,KeyError):
        return None


def board_cell(config,point):
    """Only the calibrated destination cell containing the actual drop point."""
    cells=config.get("regions",{}).get("battlefield",{}).get("cells",{})
    found=[]
    for row in cells.get("rects",[]):
        for coords in row:
            box=fg.from_xywh(coords) if isinstance(coords,list) else fg.from_xywh(coords.get("xywh"))
            if box and fg.contains(box,point,epsilon=0):
                found.append(box)
    if len(found)>1:
        # Calibrated rectangles may overlap at angled screen edges. The
        # nearest center is not proof of a different intended target.
        return None
    return found[0] if found else None


# Full control extents from the supported narrow game layout. Reject adjusted
# points outside the range; do not produce a little box around any click.
_SCREEN_BUTTONS={
    "局内·阵容预选":(.024,.005,.091,.064),
    "局外·大厅":(.785,.827,.967,.966),
    "局外·开始匹配":(.79,.845,.967,.969),
    "局外·匹配中":(.79,.845,.967,.969),
    "局外·匹配成功":(.364,.551,.638,.76),
    "局外·名次一览":(.804,.871,.989,.985),
    "局外·翻牌·下一步":(.845,.855,.995,.98),
    "局外·翻牌完成":(.845,.855,.995,.98),
    "局外·翻牌已达上限":(.845,.855,.995,.98),
    "局外·翻牌（选择奖励）":(.169,.284,.351,.771),
}


def button(frame,point,label,config):
    """Select a known control from the action's own recognized frame."""
    screen=getattr(frame,"screen",None) or {}
    name=str(screen.get("name") or "")
    key=button_id(label)
    known=targets(frame).get(key)
    if known is not None and not known["actionable"]:
        return None
    if known is not None and fg.contains(known["bbox"],point):
        return known["bbox"]
    if key == "match.spectate":
        return None
    boxes=[getattr(point,"bbox",None)]
    primary=screen.get("click")
    exact=fg.xyxy(screen.get("action_bbox"))
    if exact and primary is not None and button_id(screen.get("label") or name)==key:
        boxes.append(exact)
    rule=getattr(frame,"rule",None)
    if rule is not None:
        for attr, box in (getattr(rule,"action_boxes",None) or {}).items():
            anchor=getattr(rule,attr,None)
            if anchor and abs(point[0]-anchor[0])<.04 and abs(point[1]-anchor[1])<.035:
                boxes.append(box)
    if (name in _SCREEN_BUTTONS and primary is not None
            and button_id(screen.get("label") or name)==key):
        boxes.append(_SCREEN_BUTTONS[name])
    state=getattr(frame,"state",None)
    label=str(label)
    if state in {"备战","战斗"}:
        if label in {"展开商店","收起商店"}:
            boxes.append(shop_toggle_bbox(getattr(frame,"view",None),config))
        elif label=="刷新商店":
            boxes.append(configured(config,"regions","shop","refresh_button"))
        elif label in {"锁定商店","解锁商店"}:
            boxes.append(configured(config,"regions","shop","toggle_button"))
        elif label.startswith(("准备","开战","G准备","取消准备")) and getattr(frame,"ready_touch_point",None):
            touch=frame.ready_touch_point
            if abs(touch[0]-point[0])<.002 and abs(touch[1]-point[1])<.002:
                boxes.append(getattr(touch,"bbox",None))
    if state=="拍卖" and label.startswith("出价"):
        cfg=(config or {}).get("auction",{}).get("bid_button",{})
        boxes.append(fg.from_xywh(cfg.get("xywh")))
        boxes.append((.79,.862,.927,.988))
    box=next((b for r in boxes if (b:=fg.xyxy(r)) and fg.contains(b,point)),None)
    if box is not None and getattr(frame,"view",None) is not None:
        publish(frame,key,box,label=label,point=point)
    return box


@lru_cache(maxsize=1)
def _equipment_talent_badge():
    p=PROJECT_ROOT/"config/state_templates/equipment_talent_badge.png"
    return cv2.imread(str(p),cv2.IMREAD_GRAYSCALE) if p.is_file() else None


def _equipment_talent_boxes(gray, centers):
    """Equipment draft uses three repeated badges instead of a bright bottom rim."""
    badge=_equipment_talent_badge()
    if badge is None:
        return
    detected=[]
    gray=gray.astype(np.uint8)
    for option,x in centers:
        if not option.get("name") and not option.get("match"):
            continue
        l,t=max(0,round(x)-78),104
        area=gray[t:151,l:min(720,round(x)-27)]
        if min(area.shape[0]-badge.shape[0],area.shape[1]-badge.shape[1])<0:
            continue
        _,score,_,(u,v)=cv2.minMaxLoc(cv2.matchTemplate(area,badge,cv2.TM_CCOEFF_NORMED))
        if score>=.86:
            detected.append((option,l+u,t+v))
    if len(detected)<2 or max(y for _,_,y in detected)-min(y for _,_,y in detected)>3:
        return
    xs=sorted(x for _,x,_ in detected)
    if any(not (147<=b-a<=157 or 299<=b-a<=309) for a,b in zip(xs,xs[1:])):
        return
    for option,x,y in detected:
        option["bbox_xyxy_normalized"]=((x-4)/720,(y-3)/450,(x+135)/720,(y+192)/450)


def talent_card_boxes(view, options):
    """Locate full talent cards from their aligned, bright physical bottom edges."""
    if not options or not 1.48 <= view.width/view.height <= 1.82:
        return
    gray=np.asarray(view.convert("L").resize((720,450)),dtype=np.int16)
    diff=np.diff(gray,axis=0)
    centers=[(c,float(c["centre"])*720/view.width) for c in options]
    centers=[(c,x) for c,x in centers if 145<=x<=610]
    if len(centers)<2:
        return
    rows=np.arange(288,308)
    strengths=np.stack([diff[rows,max(0,round(x)-27):round(x)+27].mean(axis=1)
                        for _,x in centers])
    votes=(strengths>=43).sum(axis=0)
    best=int(np.argmax(votes*300+strengths.mean(axis=0)))
    if int(votes[best])<2:
        _equipment_talent_boxes(gray,centers)
        publish_cards(view,"talent",options)
        return
    baseline=int(rows[best])
    edges=(diff[baseline]>=30).astype(np.uint8).reshape(1,-1)
    edges=cv2.morphologyEx(edges,cv2.MORPH_CLOSE,np.ones((1,7),np.uint8))[0]
    x_marks=np.flatnonzero(np.diff(np.pad(edges,(1,1))))
    strips=list(zip(x_marks[::2],x_marks[1::2]))
    for option,x in centers:
        hit=[(l,r) for l,r in strips if l<x<r and 110<=r-l<=152]
        if len(hit)!=1:
            continue
        l,r=hit[0]
        # The first and last lit rows describe the outline, not the backdrop.
        top_guess=baseline-189
        u,v=round(l+12),round(r-12)
        candidates=range(top_guess-7,top_guess+8)
        top=min(candidates,key=lambda y:float(diff[y,u:v].mean()))
        if diff[top,u:v].mean()>-13:
            continue
        box=(max(0,l-2)/720,top/450,min(720,r+2)/720,(baseline+5)/450)
        option["bbox_xyxy_normalized"]=box
    if not any(card_bounds(option) for option in options):
        _equipment_talent_boxes(gray,centers)
    publish_cards(view,"talent",options)


def _auction_card_outlines(view,options):
    """Bound each recognized card by paired side edges and its top/bottom rim."""
    gray=np.asarray(view.convert("L").resize((720,450)))
    gray=cv2.GaussianBlur(gray,(3,3),0)
    dx=np.abs(cv2.Sobel(gray,cv2.CV_32F,1,0))
    dy=np.abs(cv2.Sobel(gray,cv2.CV_32F,0,1))
    vertical=np.quantile(dx[78:184],.50,axis=0)
    centers=sorted(float(card["centre"][0])*720 for card in options)
    for option in options:
        x=round(float(option["centre"][0])*720)
        if not option.get("name") or not 55<=x<=665:
            continue
        # Prefer an actual boundary near the expected card sides rather than
        # expanding from an OCR name all the way into the bidders below.
        lefts=range(max(3,x-66),max(4,x-44))
        rights=range(min(716,x+44),min(717,x+67))
        if not rights:continue
        l,r=max(lefts,key=lambda j:vertical[j]-.65*abs(j-(x-55))),max(
            rights,key=lambda j:vertical[j]-.65*abs(j-(x+55)))
        if not 100<=r-l<=122 or min(vertical[l],vertical[r])<26:
            continue
        if any(l<other<r and abs(other-x)>10 for other in centers):
            continue
        horiz=np.quantile(dy[:,l+10:r-10],.43,axis=1)
        pairs=[]
        for top in range(34,71):
            bottom=max(range(top+150,top+162),key=lambda j:horiz[j])
            if horiz[top]>=35 and horiz[bottom]>=30:
                pairs.append((min(horiz[top],horiz[bottom])+.20*horiz[top],top,bottom))
        if not pairs:
            continue
        _,top,bottom=max(pairs)
        box=(l/720,top/450,(r+1)/720,(bottom+1)/450)
        option["bbox_xyxy_normalized"]=box
        option["centre"]=((l+r+1)/1440,(top+bottom+1)/900)
    located=[c for c in options if c.get("bbox_xyxy_normalized")]
    located.sort(key=lambda c:c["bbox_xyxy_normalized"][0])
    for first,second in zip(located,located[1:]):
        if not first.get("bbox_xyxy_normalized") or not second.get("bbox_xyxy_normalized"):
            continue
        a=list(first["bbox_xyxy_normalized"]); b=list(second["bbox_xyxy_normalized"])
        if 0<a[2]-b[0]<=.018:
            a[2]=b[0]=(a[2]+b[0])/2
            first["bbox_xyxy_normalized"]=tuple(a)
            second["bbox_xyxy_normalized"]=tuple(b)
        elif a[2]-b[0]>.018:
            first.pop("bbox_xyxy_normalized",None)
            second.pop("bbox_xyxy_normalized",None)
    publish_cards(view,"auction",options)


# Side edges in the 552 x 345 reference space. All three widescreen rows
# share a bottom near 45%; five cards use their own pitch, not the four-card grid.
_CHOICE_ROW_EDGES = {
    3: ((107,214),(223,329),(338,445)),
    4: ((50,156),(165,271),(281,387),(397,502)),
    5: ((11,114),(117,220),(223,326),(330,432),(435,541)),
}


def choice_card_layout(view):
    """Return (slot count, visually supported indices) for the visible choice row."""
    cached = getattr(view, "_wxq_choice_layout", False)
    if cached is not False:
        return cached
    result = None
    if 1.55 <= view.width/max(1,view.height) <= 1.64:
        pixels = np.asarray(view.convert("RGB").resize((552,345), Image.Resampling.BOX),
                            dtype=np.int16)
        side = (np.abs(pixels[24:148,2:] - pixels[24:148,:-2]).max(axis=2) >= 12).mean(axis=0)
        bottom = np.abs(pixels[148:162] - pixels[146:160]).max(axis=2) >= 12
        for count, edges in _CHOICE_ROW_EDGES.items():
            seen = tuple(i for i,(left,right) in enumerate(edges)
                         if min(side[left-4:left+3].max(),side[right-4:right+3].max()) >= .72
                         and bottom[:,left+12:right-12].mean(axis=1).max() >= .62)
            # One card may disappear when the first of two picks has been made.
            if len(seen) >= count-(count == 5):
                result = (count, seen)
                break
    view._wxq_choice_layout = result
    return result


def choice_card_centres(layout):
    edges = _CHOICE_ROW_EDGES[layout[0]]
    return {i:(edges[i][0]+edges[i][1])/1104 for i in layout[1]}


def _choice_row_boxes(view, options, layout):
    """Use physical slot indices, never renumber after OCR misses or first pick."""
    count, seen = layout
    edges = _CHOICE_ROW_EDGES[count]
    groups = {}
    for option in options:
        x = float(option["centre"])/view.width
        hits = [i for i in seen if abs(x-(edges[i][0]+edges[i][1])/1104) <= .045]
        if len(hits)==1:
            groups.setdefault(hits[0],[]).append(option)
    for option in options:
        option.pop("bbox_xyxy_normalized",None)
    if sum(len(group)==1 for group in groups.values()) < 2:
        return
    for i, group in groups.items():
        if len(group)!=1:
            continue
        left,right=edges[i]
        group[0]["bbox_xyxy_normalized"] = ((left+1)/552,.022,(right-1)/552,.450)
    publish_cards(view,"choice",options)


def option_boxes(options, width, *, lane, view=None):
    """Give complete card slots only for a separated, recognizable row.
    
    No extrapolation for a single OCR fragment or for overlapping rows.
    """
    if lane not in {"choice","talent","auction"} or not (2<=len(options)<=6):
        return
    if lane=="choice" and view is not None:
        layout = choice_card_layout(view)
        # Do not alter the (different) equipment-selection strategy.
        equipment_row = all((c.get("match") or {}).get("category")=="装备" for c in options)
        if layout is not None and not equipment_row:
            _choice_row_boxes(view,options,layout)
            return
        if len(options)==5 and not equipment_row:
            return  # No legacy rectangular guess for an unproven five-card row.
    if lane=="auction" and view is not None and 1.55<=view.width/max(1,view.height)<=1.66:
        _auction_card_outlines(view,options)
        return
    centers=[c["centre"] if lane=="auction" else float(c["centre"])/width for c in options]
    if lane=="auction":
        centers=[c[0] for c in centers]
    if any(b-a<.105 for a,b in zip(centers,centers[1:])):return
    for i,(option,x) in enumerate(zip(options,centers)):
        neighbors=[abs(y-x) for j,y in enumerate(centers) if i!=j]
        half=min(.089 if lane=="talent" else .072, min(neighbors)*.47)
        a,b={"talent":(.235,.77),"choice":(.085,.62),"auction":(.10,.57)}[lane]
        box=fg.xyxy((max(0.,x-half),a,min(1.,x+half),b))
        if box:
            option["bbox_xyxy_normalized"]=box
    if view is not None:
        publish_cards(view,lane,options)
