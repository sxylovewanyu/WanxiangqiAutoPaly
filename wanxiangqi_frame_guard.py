"""Single-use input bounds; only shop purchases recheck a freshly captured name."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from queue import Queue, Empty
from threading import Thread, Lock, Event
from time import monotonic, time
from typing import Callable
import math
import random
import re
from collections import OrderedDict

from PIL import Image
import cv2
import numpy as np

from wanxiangqi.roi_similarity import compare as compare_aligned_roi
import wanxiangqi_roi_archive as archive
from wanxiangqi_shop_verify import score_fresh, template_for

from wanxiangqi.geometry import Box, Point, LocatedPoint, xyxy, from_xywh


class ActionCancelled(RuntimeError):
    """The proposed input was not sent."""


class TargetChanged(ActionCancelled):
    """A structurally valid fresh capture failed target similarity."""


class MatchActionDisabled(ActionCancelled):
    """This specific action is suspended for the remainder of the match."""


_rejection_scope = None
ACTION_FAILURE_LIMIT = 3
_match_failures = {}
_match_disabled = set()
_recovery_pending = OrderedDict()
_observed_effect_keys = set()


def reset_match_failures():
    _match_failures.clear()
    _match_disabled.clear()
    _recovery_pending.clear()
    _observed_effect_keys.clear()


def _match_action_key(label):
    raw=str(label or "").strip()
    normalized=_action_label(raw)
    if normalized == "选择天赋":
        # Coordinate jitter is not a new action; the card name is.
        tail=re.search(r"\(\s*-?\d+\s*,\s*-?\d+\s*\)\s*([^（(]+)",raw)
        if tail:
            return f"选择天赋 {tail.group(1).strip()}"
    return normalized


def _in_match():
    return bool(_rejection_scope and _rejection_scope[0]=="match")


def match_action_disabled(key: str) -> bool:
    """Read the same match-local breaker used by send, without consuming a frame."""
    return _in_match() and key in _match_disabled


def _note_action_failure(key, *, wall=None):
    if not _in_match() or not key or key in _match_disabled:
        return
    count=_match_failures.get(key,0)+1
    _match_failures[key]=count
    if count >= ACTION_FAILURE_LIMIT:
        _match_disabled.add(key)
        _recovery_pending[key]=time() if wall is None else wall
        print(f"动作停用：{key} 连续失败 {count} 次，本局不再执行，等待新帧按一次空格",flush=True)


def note_deploy_outcome(hero, success):
    """Board population confirmed this deploy or showed it did not take effect."""
    if not _in_match() or not hero:
        return
    key=f"拖拽 {hero}"
    _observed_effect_keys.add(key)
    if success:
        _match_failures.pop(key,None)
    else:
        _note_action_failure(key)


def next_recovery(captured_at):
    """Claim once after a newer in-game frame, never another attempt on uncertainty."""
    if not _in_match() or not _recovery_pending:
        return None
    key,failed_at=next(iter(_recovery_pending.items()))
    if captured_at <= failed_at:
        return None
    del _recovery_pending[key]
    return key


def set_rejection_scope(scope):
    global _rejection_scope
    _rejection_scope=scope


def clear_rejection_history():
    set_rejection_scope(None)


def _action_label(label):
    label=re.sub(r"^(?:点击|按键)\s+","",str(label or "")).strip()
    return re.split(r":\s*(?:drag|swipe)|\s*[（(][+-]?\d",label,maxsplit=1)[0].strip()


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
    # Legacy-shaped/flat readers use the mean over the whole supplied patch.
    # An isolated peak is diagnostic only and cannot cancel input.
    delta=cv2.absdiff(left,right)
    return max(0.,100.-cv2.mean(delta)[0]*(100./6.75))


def verify_frames(old_frame, new_frame) -> bool:
    """Use shaped inputs for aligned SSIM; keep the flat-buffer API compatible."""
    if isinstance(old_frame,Image.Image) and isinstance(new_frame,Image.Image):
        return old_frame.size==new_frame.size and compare_aligned_roi(
            old_frame.convert("RGB").tobytes(),new_frame.convert("RGB").tobytes(),
            old_frame.size).passed
    if (isinstance(old_frame,np.ndarray) and isinstance(new_frame,np.ndarray)
            and old_frame.ndim==3 and old_frame.shape==new_frame.shape
            and old_frame.shape[2]==3 and old_frame.dtype==new_frame.dtype==np.uint8):
        h,w=old_frame.shape[:2]
        return compare_aligned_roi(old_frame.tobytes(),new_frame.tobytes(),(w,h)).passed
    return similarity_score(old_frame,new_frame) > SIMILARITY_THRESHOLD


def verify_roi(old_frame, new_frame, bbox) -> bool:
    """Compare only the same normalized XYXY region in equal-sized screenshots."""
    box = xyxy(bbox)
    if box is None:
        return False
    if isinstance(old_frame, Image.Image) and isinstance(new_frame, Image.Image):
        return old_frame.size == new_frame.size and verify_frames(
            old_frame.crop(pixel_box(old_frame.size,box)),
            new_frame.crop(pixel_box(new_frame.size,box)))
    if (isinstance(old_frame, np.ndarray) and isinstance(new_frame, np.ndarray)
            and old_frame.shape == new_frame.shape and old_frame.ndim in (2, 3)):
        height, width = old_frame.shape[:2]
        l,t,r,b = pixel_box((width,height),box)
        return verify_frames(old_frame[t:b,l:r],new_frame[t:b,l:r])
    return False


@dataclass
class Intent:
    frame: Image.Image
    boxes: tuple[Box,...]
    points: tuple[Point,...]
    geometry: tuple[float,...] | None = None
    used: bool = False
    board_exit: bool = False
    shop_purchase: str | None = None
    archive_label: str | None = None
    exact_center: bool = False
    verify_shop_name: bool = True


_intent:ContextVar[Intent|None]=ContextVar("wxq_action_intent", default=None)
_sent:ContextVar[bool]=ContextVar("wxq_transport_authorized", default=False)


@dataclass
class ShopPair:
    frame: Image.Image
    targets: tuple
    next_index: int = 0
    failed: bool = False


_shop_pair = ContextVar("wxq_shop_pair", default=None)


@contextmanager
def shop_pair(frame, targets):
    """Allow exactly two ordered, disjoint shop targets from an unused frame."""
    pair = tuple((name, xyxy(box)) for name, box in targets)
    if (frame is None or getattr(frame,"_wxq_consumed_frame",False) or len(pair)!=2
            or any(not name or box is None for name,box in pair) or _shop_pair.get() is not None):
        raise ActionCancelled("连买取消：缺少两个独立的当前牌位")
    first, second = pair[0][1],pair[1][1]
    if min(first[2],second[2]) > max(first[0],second[0]) and min(first[3],second[3]) > max(first[1],second[1]):
        raise ActionCancelled("连买取消：两个牌位范围重叠")
    scope = ShopPair(frame,pair)
    token = _shop_pair.set(scope)
    try:
        yield scope
    finally:
        _shop_pair.reset(token)


def shop_pair_allows(frame, name, box):
    pair = _shop_pair.get()
    return bool(pair is not None and pair.frame is frame and not pair.failed
                and pair.next_index < len(pair.targets)
                and pair.targets[pair.next_index] == (name,xyxy(box)))


def _shop_pair_intent(intent):
    if (intent is not None and intent.shop_purchase and len(intent.boxes)==1
            and shop_pair_allows(intent.frame,intent.shop_purchase,intent.boxes[0])):
        return _shop_pair.get()
    return None


@contextmanager
def bind(frame, boxes, points, *, geometry=None, board_exit=False, context_boxes=(),
         shop_purchase=None, archive_label=None, exact_center=False, verify_shop_name=True):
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
                    board_exit=valid_exit, archive_label=archive_label,
                    shop_purchase=shop_purchase if len(points)==len(combined)==1 else None,
                    exact_center=bool(exact_center and shop_purchase and len(combined)==1),
                    verify_shop_name=bool(verify_shop_name))
    else:
        # Keep the origin so even a missing range makes this frame single-use.
        plan=Intent(frame,(),points,geometry)
    token=_intent.set(plan)
    try:
        yield
    finally:
        _intent.reset(token)


def dismiss_overlay(frame, geometry, action):
    """Bind an already recognized overlay to a single dismissal, without recapture."""
    box = (0., 0., 1., 1.)
    plan = Intent(frame, (box,), (), geometry)
    token = _intent.set(plan)
    try:
        return send((), None, action)
    finally:
        _intent.reset(token)


def send_scoped_shortcut(frame, box, geometry, action):
    """Keyboard action with its own fresh, explicitly located overlay proof."""
    region=xyxy(box)
    if frame is None or region is None:
        raise ActionCancelled("快捷键取消：缺少当前帧的天赋预览边界")
    plan=Intent(frame,(region,),(),geometry)
    token=_intent.set(plan)
    try:
        return send((),None,action)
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


def send_recovery_space(frame, action):
    """Authorize only the fixed emergency shortcut on an unused recognition frame."""
    if frame is None or getattr(frame,"_wxq_consumed_frame",False):
        raise ActionCancelled("恢复空格取消：没有新的识别帧")
    setattr(frame,"_wxq_consumed_frame",True)
    token=_sent.set(True)
    try:
        return action()
    finally:
        _sent.reset(token)


def send(points, latest:Callable[[Intent, tuple[tuple[int,int,int,int],...]], tuple[bytes,...]] | None,
         action:Callable[[],object], *, audit=None):
    """Track real attempts at the common entry for both input backends."""
    intent=active()
    key=_match_action_key((audit or {}).get("label")) if _in_match() else ""
    if key and match_action_disabled(key):
        # Leave this frame available for other actions. Do not log another attempt.
        raise MatchActionDisabled(f"本局已停用：{key}")
    pair = _shop_pair_intent(intent)
    countable=bool(key and intent is not None and not intent.used
                   and (pair is not None or not getattr(intent.frame,"_wxq_consumed_frame",False)))
    try:
        result=_send_once(points,latest,action,audit=audit)
    except (RuntimeError,OSError,ValueError):
        if pair is not None:
            pair.failed=True
        if countable:
            _note_action_failure(key)
        raise
    if pair is not None:
        if result is False:
            pair.failed=True
        else:
            pair.next_index += 1
    if countable:
        if result is False:
            _note_action_failure(key)
        elif key not in _observed_effect_keys:
            _match_failures.pop(key,None)
    return result


def _send_once(points, latest, action, *, audit=None):
    """Authorize once from the recognition frame; acquire fresh pixels only to buy."""
    intent=active()
    pair = _shop_pair.get()
    if (intent is None or intent.used
            or (pair is not None and pair.frame is intent.frame and _shop_pair_intent(intent) is None)
            or (getattr(intent.frame,"_wxq_consumed_frame",False) and _shop_pair_intent(intent) is None)):
        raise ActionCancelled("帧验证取消：没有可用的原识别帧或完整目标范围")
    if not intent.boxes:
        invalidate()
        raise ActionCancelled("帧验证取消：识别器没有给出完整目标范围")
    if len(points)!=len(intent.points) or any(
        abs(x-u)>.002 or abs(y-v)>.002
        for (x,y),(u,v) in zip(points,intent.points)
    ) or any(not contains(box,point) for point,box in zip(points,intent.boxes)):
        invalidate()
        raise ActionCancelled("帧验证取消：动作坐标不在原识别目标内")
    invalidate()  # Burn the ordinary frame; only the scoped shop pair can continue.
    label = _action_label((audit or {}).get("label"))
    purchase = intent.shop_purchase
    verify_name = bool(purchase and intent.verify_shop_name)
    if not purchase and (label.startswith("购买 ") or label.startswith("购买商店牌位")):
        raise ActionCancelled("帧验证取消：购买缺少本帧已识别的牌名")
    log_success = audit is not None and archive.enabled()
    original = {}
    if audit is not None and archive.planned_enabled():
        regions = []
        for i, box in enumerate(intent.boxes[:len(points)]):
            l, t, r, b = pixel_box(intent.frame.size, box)
            original[i] = _crop(intent.frame, box)
            role = ("起点" if i == 0 else "落点") if len(points) > 1 else "目标"
            regions.append((role, (r-l,b-t), original[i]))
        if regions:
            archive.save_planned(intent.archive_label or label or str(audit.get("action") or "动作"),
                                 tuple(regions))
    actual = (None,) * len(intent.boxes)
    score = cutoff = None
    if verify_name:
        template = template_for(purchase)
        if template is None:
            raise ActionCancelled("帧验证取消：牌名模板缺失或无法可靠区分")
        if latest is None:
            raise ActionCancelled("帧验证取消：购买缺少新帧采集入口")
        pixels = pixel_box(intent.frame.size, intent.boxes[0])
        try:
            actual = tuple(latest(intent, (pixels,)))
        except (RuntimeError, ValueError, OSError, TimeoutError) as exc:
            raise ActionCancelled(f"帧验证取消：未取到可用新帧（{exc}）") from exc
        l, t, r, b = pixels
        if len(actual) != 1 or not isinstance(actual[0], bytes) or len(actual[0]) != (r-l)*(b-t)*3:
            raise ActionCancelled("帧验证取消：新裁片不完整或尺寸不符")
        variant, cutoff = template
        score = score_fresh(actual[0], pixels, variant)
        if not score > cutoff:
            raise TargetChanged(f"帧验证取消：牌名模板 {score:.1f} / 门槛 {cutoff:.1f}，等待重新识别")
    token = _sent.set(True)
    try:
        result = action()
    finally:
        _sent.reset(token)
    if log_success and result is not False:
        archive.save_success({
            **audit, "time":datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "result":"input_sent", "secondary_verification":verify_name,
            "frame_size":intent.frame.size, "recognition_points":intent.points,
            "regions":[{"role":"context" if i>=len(points) else (
                        "target" if len(points)==1 else ("source" if i==0 else "destination")),
                        "bbox_xyxy_normalized":box, "bbox_px":pixel_box(intent.frame.size,box),
                        "similarity":round(score,4) if score is not None else None,
                        "profile":"shop_name_template" if verify_name else
                                  "shop_recognition_frame" if purchase else "verification_disabled",
                        **({"shop_scores":{"name":round(score,4),"threshold":round(cutoff,4)}}
                           if verify_name else {})}
                       for i,box in enumerate(intent.boxes)]
        },tuple(original[i] if i in original else _crop(intent.frame,box)
                for i,box in enumerate(intent.boxes)),actual)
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
        if intent.exact_center:
            l,t,r,b=intent.boxes[0]
            x,y,w,h=geometry
            px,py=round(x+w*(l+r)/2),round(y+h*(t+b)/2)
        else:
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
