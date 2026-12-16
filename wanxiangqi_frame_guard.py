"""One-shot, fail-closed pre-input validation. No recognition on the verifier."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from queue import Queue, Empty
from threading import Thread, Lock, Event
from time import monotonic
from typing import Callable
import math
import random

from PIL import Image
import cv2
import numpy as np

from wanxiangqi.login import verify_entry
import wanxiangqi_roi_archive as archive
from wanxiangqi_shop_verify import score_fresh, template_for

from wanxiangqi.geometry import Box, Point, LocatedPoint, xyxy, from_xywh


class ActionCancelled(RuntimeError):
    """The proposed input was not sent."""


def contains(box: Box, point: Point, *, epsilon=.001) -> bool:
    l,t,r,b=box
    x,y=point
    return l-epsilon <= x <= r+epsilon and t-epsilon <= y <= b+epsilon


def pixel_box(size,box: Box):
    w,h=size
    l,t,r,b=box
    return math.floor(l*w),math.floor(t*h),math.ceil(r*w),math.ceil(b*h)


def _crop(im:Image.Image,box:Box)->bytes:
    # Keep original resolution; no hashing/downsampling that can lose a price glyph.
    return im.crop(pixel_box(im.size, box)).convert("RGB").tobytes()


SIMILARITY_THRESHOLD = 60.0


def similarity_score(old_frame, new_frame) -> float:
    """0–100 similarity of two equal-sized target crops or aligned RGB buffers."""
    if isinstance(old_frame, Image.Image) and isinstance(new_frame, Image.Image):
        if old_frame.size != new_frame.size:
            return 0.0
        old_frame=old_frame.convert("RGB").tobytes()
        new_frame=new_frame.convert("RGB").tobytes()
    if isinstance(old_frame,bytes) and isinstance(new_frame,bytes):
        if not old_frame or len(old_frame)!=len(new_frame):
            return 0.0
        if old_frame==new_frame:
            return 100.0
        left,right=np.frombuffer(old_frame,np.uint8),np.frombuffer(new_frame,np.uint8)
    elif isinstance(old_frame,np.ndarray) and isinstance(new_frame,np.ndarray):
        if (old_frame.shape!=new_frame.shape or not old_frame.size
                or old_frame.dtype!=np.uint8 or new_frame.dtype!=np.uint8):
            return 0.0
        left,right=old_frame.ravel(),new_frame.ravel()
    else:
        return 0.0
    # One C/OpenCV difference, no downsampling, OCR, or template search.
    # Bound both peak and mean so a changed digit cannot be diluted by a
    # large static part of the same target rectangle.
    delta=cv2.absdiff(left,right)
    _,peak,_,_=cv2.minMaxLoc(delta)
    mean=cv2.mean(delta)[0]
    return max(0.,100.-max(peak*(100./60.),mean*(100./6.75)))


def _button_similarity(old: bytes, new: bytes, bounds: tuple[int, ...]) -> float:
    """保留完整按钮和中央文字的边缘，允许底色光效缓慢变化。"""
    left, top, right, bottom = bounds
    w, h = right - left, bottom - top
    if min(w, h) < 24 or len(old) != len(new) or len(old) != w*h*3:
        return 0.0
    a, b = (np.frombuffer(raw, np.uint8).reshape(h, w, 3) for raw in (old, new))
    delta = cv2.absdiff(a, b)
    if delta.max() > 64 or delta.mean() > 7:
        return 0.0

    def edges(rgb):
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
        return gray - cv2.GaussianBlur(gray, (0, 0), 3)

    x, y = edges(a), edges(b)
    center = np.s_[h//5:4*h//5, w//4:3*w//4]
    if min(x[center].std(), y[center].std()) < 3:
        return 0.0
    score = min(float(cv2.matchTemplate(u, v, cv2.TM_CCORR_NORMED)[0, 0])
                for u, v in ((x, y), (x[center], y[center])))
    return 100 * score if score >= .98 else 0.0


def _mirror_similarity(old, new, bounds):
    """镜面持续闪烁。对齐整牌并分别复核底部牌名与右上角费用。"""
    l,t,r,b = bounds
    h,w = b-t,r-l
    if min(h,w) < 60 or len(old) != len(new) or len(old) != h*w*3:
        return 0.
    a,b = (np.frombuffer(raw,np.uint8).reshape(h,w,3) for raw in (old,new))
    if cv2.absdiff(a,b).mean() > 23:
        return 0.
    scores = []
    for roi, cutoff in ((np.s_[:,:], .78), (np.s_[4*h//5:,w//6:5*w//6], .96),
                        (np.s_[:h//3,3*w//4:], .95)):
        x,y = a[roi], b[roi]
        if min(x.std(),y.std()) < 10:
            return 0.
        score = float(cv2.matchTemplate(x,y,cv2.TM_CCOEFF_NORMED)[0,0])
        if score < cutoff:
            return 0.
        scores.append(score)
    return 100*min(scores)


def _hero_cell_similarity(old, new, bounds):
    """目标英雄有待机动作，检查同一格内完整身形、色彩及中央区域。"""
    l,t,r,b = bounds
    h,w = b-t,r-l
    if min(h,w)<48 or len(old)!=len(new) or len(old)!=h*w*3:
        return 0.
    a,b = (np.frombuffer(raw,np.uint8).reshape(h,w,3) for raw in (old,new))
    if cv2.absdiff(a,b).mean()>13:
        return 0.
    scores=[]
    for roi in (np.s_[:,:],np.s_[:3*h//4,w//5:4*w//5]):
        x,y = (cv2.GaussianBlur(im[roi],(0,0),min(h,w)/25) for im in (a,b))
        if min(np.std(im,axis=(0,1)).mean() for im in (x,y)) < 12:
            return 0.
        scores.append(float(cv2.matchTemplate(x,y,cv2.TM_CCOEFF_NORMED)[0,0]))
    return 100*min(scores) if min(scores)>.90 else 0.


def _dynamic_control(intent):
    """只对当前帧已登记、范围完全相同的可操作控件复核轮廓。"""
    controls = {"round.ready", "round.fight", "shop.expand", "shop.collapse",
                "shop.refresh", "shop.lock", "shop.unlock", "player.upgrade"}
    return any(item.get("actionable") and item.get("bbox") == intent.boxes[0]
               and (key in controls or key.startswith("bench."))
               for key, item in getattr(intent.frame, "_wxq_targets", {}).items())


def verify_frames(old_frame, new_frame) -> bool:
    """True iff the two supplied target images score strictly above 60."""
    return similarity_score(old_frame,new_frame) > SIMILARITY_THRESHOLD


def verify_roi(old_frame, new_frame, bbox) -> bool:
    """Compare only the same normalized XYXY region in equal-sized screenshots."""
    box = xyxy(bbox)
    if box is None:
        return False
    if isinstance(old_frame, Image.Image) and isinstance(new_frame, Image.Image):
        return old_frame.size == new_frame.size and verify_frames(
            _crop(old_frame, box), _crop(new_frame, box))
    if (isinstance(old_frame, np.ndarray) and isinstance(new_frame, np.ndarray)
            and old_frame.shape == new_frame.shape and old_frame.ndim in (2, 3)):
        height, width = old_frame.shape[:2]
        l,t,r,b = pixel_box((width,height),box)
        return verify_frames(old_frame[t:b,l:r],new_frame[t:b,l:r])
    return False


def _talent_ink(patch, kind):
    """Extract foreground strokes, not the translucent card or board behind it."""
    card = cv2.resize(patch, (244, 344), interpolation=cv2.INTER_AREA)
    if kind == "title":
        # Bronze as well as silver lettering: local contrast in red, not
        # an absolute white threshold, and a narrow strip above the divider.
        gray = card[190:216, 32:212, 0].astype(np.float32)
    elif kind == "description":
        gray = cv2.cvtColor(card[238:307, 13:231], cv2.COLOR_RGB2GRAY).astype(np.float32)
    else:
        # Ignore the shared medal rim. Compare the emblem inside it.
        gray = cv2.cvtColor(card[66:118, 93:151], cv2.COLOR_RGB2GRAY).astype(np.float32)
    base = cv2.GaussianBlur(gray, (0, 0), 2.3)
    return np.clip(gray-base-(3 if kind == "icon" else 10), 0, 55)


def _ink_similarity(a, b):
    energy = float(np.linalg.norm(a)*np.linalg.norm(b))
    if energy < 1:
        return 0.0
    return min(1.0, float(np.sum(a*b))/energy)


def _same_description(a, b):
    score = _ink_similarity(a,b)
    if score < .96:
        return 0.0
    # A changed digit or short word must not be hidden by a long identical
    # paragraph. Inspect localized strong stroke changes, not background noise.
    ra, rb = a >= 22, b >= 22
    strong_diff = (ra & (b < 11)) | (rb & (a < 11))
    local = cv2.boxFilter(strong_diff.astype(np.float32), -1, (12,12), normalize=False)
    if float(local.max()) >= 23:
        return 0.0
    return score


def _talent_similarity(old, new, pixel_bounds, strict_score):
    """Verify the registered same slot using its face, not moving board pixels."""
    l,t,r,b=pixel_bounds
    h,w=b-t,r-l
    if min(h,w)<50 or len(old)!=h*w*3 or len(new)!=h*w*3:
        return 0.0
    first,second=[np.frombuffer(raw,np.uint8).reshape(h,w,3) for raw in (old,new)]
    title, icon, desc = ((_talent_ink(first,k),_talent_ink(second,k))
                         for k in ("title","icon","description"))
    if any(np.count_nonzero(a>=12)<32 or np.count_nonzero(b>=12)<32
           for a,b in (title, icon, desc)):
        return 0.0
    name_score, icon_score = _ink_similarity(*title), _ink_similarity(*icon)
    details = _same_description(*desc)
    if name_score<.90 or icon_score<.85 or details==0:
        return 0.0
    return 100*min(name_score,icon_score,details)


def _talent_boxes(intent):
    return {e["bbox"] for key,e in getattr(intent.frame,"_wxq_targets",{}).items()
            if key.startswith("talent.") and e.get("actionable")}

@dataclass
class Intent:
    frame: Image.Image
    boxes: tuple[Box,...]
    points: tuple[Point,...]
    geometry: tuple[float,...] | None = None
    expected: tuple[bytes,...] = ()
    used: bool = False
    board_exit: bool = False
    shop_purchase: str | None = None
    verify_destination: bool = True
    animated_button: bool = False
    login_entry: bool = False


_intent:ContextVar[Intent|None]=ContextVar("wxq_action_intent", default=None)
_sent:ContextVar[bool]=ContextVar("wxq_transport_authorized", default=False)


@contextmanager
def bind(frame, boxes, points, *, geometry=None, board_exit=False, context_boxes=(),
         shop_purchase=None, verify_destination=True, animated_button=False, login_entry=False):
    """Bind only the recognition frame, not whatever frame was captured last."""
    if frame is None and not boxes and not points:
        yield
        return
    points = tuple(points or ())
    checked=tuple(xyxy(b) for b in (boxes or ()))
    context=tuple(xyxy(b) for b in context_boxes)
    valid_exit=False
    if board_exit and len(points)==2 and len(checked)==1:
        start,end=points
        valid_exit=(abs(start[0]-end[0]) < .002 and 1.0 <= end[1] <= 1.035)
    valid=frame is not None and bool(checked) and None not in (*checked,*context) and (
        len(checked)==len(points) or valid_exit and not context)
    if frame is None:
        plan=None
    elif valid:
        combined=(*checked,*context)
        plan=Intent(frame,combined,points,geometry,
                    expected=tuple(_crop(frame,b) for b in combined),board_exit=valid_exit,
                    shop_purchase=shop_purchase if len(points)==len(combined)==1 else None,
                    login_entry=login_entry and len(points)==1 and not shop_purchase,
                    animated_button=animated_button and len(points)==1 and not shop_purchase,
                    verify_destination=not (not verify_destination and len(points)==len(checked)==2))
    else:
        # Keep the origin so even a missing range makes this frame single-use.
        plan=Intent(frame,(),points,geometry)
    token=_intent.set(plan)
    try:
        yield
    finally:
        _intent.reset(token)


def dismiss_overlay(frame, geometry, latest, action):
    """无按钮时复核整幅游戏视口，凭据只用于本次关闭，不生成虚构点击点。"""
    box = (0., 0., 1., 1.)
    plan = Intent(frame, (box,), (), geometry, expected=(_crop(frame,box),))
    token = _intent.set(plan)
    try:
        return send((), latest, action)
    finally:
        _intent.reset(token)


def backend_authorized() -> bool:
    return _sent.get()


def active() -> Intent | None:
    return _intent.get()


def invalidate() -> None:
    intent=active()
    if intent is not None:
        intent.used=True
        setattr(intent.frame,"_wxq_consumed_frame",True)


def send(points, latest:Callable[[Intent, tuple[tuple[int,int,int,int],...]], tuple[bytes,...]],
         action:Callable[[],object], *, audit=None):
    """Acquire fresh target bytes out of band; authorize exactly one send."""
    intent=active()
    if intent is None or intent.used or getattr(intent.frame,"_wxq_consumed_frame",False):
        raise ActionCancelled("帧验证取消：没有可用的原识别帧或完整目标范围")
    if not intent.expected:
        invalidate()
        raise ActionCancelled("帧验证取消：识别器没有给出完整目标范围")
    if len(points)!=len(intent.points) or any(
        abs(x-u)>.002 or abs(y-v)>.002
        for (x,y),(u,v) in zip(points,intent.points)
    ) or any(not contains(box,point) for point,box in zip(points,intent.boxes)):
        invalidate()
        raise ActionCancelled("帧验证取消：动作坐标不在原识别目标内")
    invalidate()  # changed or sent, this origin cannot authorize a second action
    log_success=audit is not None and archive.enabled()
    # The deploy destination still has coordinates and a debug crop, but never votes.
    capture_indices=tuple(i for i in range(len(intent.boxes))
                          if i!=1 or intent.verify_destination or log_success)
    capture_boxes=tuple(intent.boxes[i] for i in capture_indices)
    template = template_for(intent.shop_purchase) if intent.shop_purchase else None
    if intent.shop_purchase and template is None:
        raise ActionCancelled("帧验证取消：牌名模板缺失或无法可靠区分")
    expected=tuple(intent.expected[i] for i in capture_indices)
    pixel_boxes=tuple(pixel_box(intent.frame.size,b) for b in capture_boxes)
    try:
        actual=tuple(latest(intent,pixel_boxes))
    except (RuntimeError,ValueError,OSError,TimeoutError) as exc:
        raise ActionCancelled(f"帧验证取消：未取到可用新帧（{exc}）") from exc
    scores=None
    talent_boxes=_talent_boxes(intent)
    dynamic = _dynamic_control(intent)
    hero_cell = (len(intent.points)==2 and intent.verify_destination and dynamic
                 and any(k.startswith("bench.") and v.get("bbox")==intent.boxes[0]
                         for k,v in intent.frame._wxq_targets.items()))
    mirror = dynamic and any(key.startswith("bench.") and item.get("actionable")
        and item.get("label") in ("无穷镜像","万镜") and item.get("bbox")==intent.boxes[0]
        for key,item in intent.frame._wxq_targets.items())
    shop_detail = None
    if len(actual)==len(expected):
        if intent.shop_purchase:
            variant, cutoff = template
            score = score_fresh(actual[0], pixel_boxes[0], variant)
            shop_detail = {"name":score, "threshold":cutoff}
            scores = (score,)
            passed = score > cutoff
        elif dynamic or log_success or talent_boxes or intent.animated_button or intent.login_entry:
            def score_roi(i,a,b,box,pixels):
                if i==1 and not intent.verify_destination:
                    return None
                if i == 0 and intent.login_entry:
                    return verify_entry(a, b, pixels)
                if i == 0 and intent.animated_button:
                    return _button_similarity(a, b, pixels)
                score=similarity_score(a,b)
                if i == 1 and hero_cell and score <= SIMILARITY_THRESHOLD:
                    return _hero_cell_similarity(a,b,pixels)
                if i == 0 and dynamic and score <= SIMILARITY_THRESHOLD:
                    if mirror:
                        return _mirror_similarity(a,b,pixels)
                    return _button_similarity(a,b,pixels)
                return _talent_similarity(a,b,pixels,score) if box in talent_boxes else score
            scores=tuple(score_roi(i,a,b,box,pixels) for i,a,b,box,pixels in
                         zip(capture_indices,expected,actual,capture_boxes,pixel_boxes))
            passed=all(score>SIMILARITY_THRESHOLD for score in scores if score is not None)
        else:
            passed=all(verify_frames(a,b) for i,a,b in zip(capture_indices,expected,actual)
                       if i!=1 or intent.verify_destination)
    else:
        passed=False
    if not passed:
        detail = ""
        if shop_detail is not None:
            detail = "（牌名模板 %.1f / 门槛 %.1f）" % (shop_detail["name"],shop_detail["threshold"])
        elif scores and len(intent.points) == 2:
            failed = [name for name, score in zip(("起点", "落点"), scores)
                      if score is not None and score <= SIMILARITY_THRESHOLD]
            if failed:
                detail = "（" + "、".join(failed) + "）"
        raise ActionCancelled("帧验证取消：目标区域已变化，等待重新识别"+detail)
    token=_sent.set(True)
    try:
        result=action()
    finally:
        _sent.reset(token)
    if log_success and result is not False:
        archive.save_success({
            **audit, "time":datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "result":"input_sent",
            "similarity_threshold":shop_detail["threshold"] if shop_detail else SIMILARITY_THRESHOLD,
            "frame_size":intent.frame.size, "recognition_points":intent.points,
            "regions":[{"role":"context" if i>=len(points) else (
                            "target" if len(points)==1 else ("source" if i==0 else "destination")),
                        "bbox_xyxy_normalized":box,"bbox_px":pixels,
                        "similarity":round(score,4) if score is not None else None,
                        "profile":("not_verified" if score is None else
                                   "shop_name_template" if intent.shop_purchase else
                                   "login_entry" if i == 0 and intent.login_entry else
                                   "animated_button" if i == 0 and intent.animated_button else
                                   "hero_cell" if i == 1 and hero_cell else
                                   "mirror_card" if i == 0 and mirror else
                                   "dynamic_control" if i == 0 and dynamic else
                                   "talent_title_icon_description" if box in talent_boxes else "strict_pixels"),
                        **({"shop_scores": {k:round(v,4) for k,v in shop_detail.items()}}
                           if shop_detail is not None else {})}
                       for i,(box,pixels,score) in zip(capture_indices,zip(capture_boxes,pixel_boxes,scores))]
        },expected,actual)
    return result


def random_click_point(box: Box, geometry) -> tuple[int,int]:
    """Uniform discrete point in the centered 70%-wide, 80%-high subrectangle."""
    valid=xyxy(box)
    if valid is None:
        raise ActionCancelled("帧验证取消：无法在没有有效目标范围时取点击点")
    l,t,r,b=valid
    x,y,w,h=geometry
    lo_x=math.ceil(x+w*(l+.15*(r-l)))
    hi_x=math.floor(x+w*(r-.15*(r-l)))
    lo_y=math.ceil(y+h*(t+.10*(b-t)))
    hi_y=math.floor(y+h*(b-.10*(b-t)))
    if lo_x>hi_x or lo_y>hi_y:
        raise ActionCancelled("帧验证取消：目标内部没有可用的点击像素")
    return random.randint(lo_x,hi_x),random.randint(lo_y,hi_y)


def send_click(point, latest, geometry, action, *, audit=None):
    """Verify first, then choose the actual click pixel before the single dispatch."""
    intent=active()
    def dispatch():
        px,py=random_click_point(intent.boxes[0],geometry)
        if audit is not None:
            audit["input_points_px"]=[(px,py)]
        return action(px,py)
    return send((point,),latest,dispatch,audit=audit)


class CaptureWorker:
    """Single capture producer. A timeout never retries or sends an old frame."""
    def __init__(self,capture,*,timeout=.80):
        self.capture=capture
        self.timeout=timeout
        self.queue=Queue(maxsize=1)
        self.busy=Lock()
        Thread(target=self._run,daemon=True,name="wxq-target-capture").start()

    def _run(self):
        while True:
            fn,response,cancel,deadline=self.queue.get()
            try:
                if cancel.is_set() or monotonic()>=deadline:
                    continue
                try:
                    response.put_nowait((True,fn(self.capture)))
                except Exception as exc:
                    response.put_nowait((False,exc))
            finally:
                self.busy.release()

    def request(self,operation):
        if not self.busy.acquire(blocking=False):
            raise TimeoutError("截图线程繁忙")
        response=Queue(maxsize=1)
        cancel=Event()
        deadline=monotonic()+self.timeout
        self.queue.put_nowait((operation,response,cancel,deadline))
        try:
            ok,value=response.get(timeout=max(0,deadline-monotonic()))
        except Empty:
            cancel.set()
            raise TimeoutError(f"新图超时，限时 {self.timeout:g} 秒") from None
        if not ok:
            raise value
        return value


def crop_targets(im: Image.Image,size,boxes):
    if im.size!=size:
        raise ValueError("视口尺寸已变化")
    return tuple(im.crop(box).convert("RGB").tobytes() for box in boxes)
