#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""macOS 窗口截图 + 受帧验证约束的 Android 输入。直接运行会执行真实操作。"""
import atexit
import os
import struct
import subprocess
import sys
import time

from wanxiangqi.adb import AdbSettings, VIEW_SIZE
from wanxiangqi_env import ensure_dependencies
from wanxiangqi_timing import timed

ensure_dependencies()
settings = AdbSettings.from_env()
ADB, DEV, DISPLAY = settings.executable, settings.serial, settings.display
GW, GH = VIEW_SIZE
DW, DH = settings.width, settings.height

import numpy as np
import cv2
import wanxiangqi_reader as wr
from wanxiangqi.geometry import region_center
from wanxiangqi.latest_frame import Captured, FramePending, LatestFramePump
import wanxiangqi_actions as wa
import wanxiangqi_frame_guard as guard
from PIL import Image


_RAW_SCREEN_SUPPORTED = True
_CAPTURE_FAILURES = 0
_NEXT_DEVICE_PROBE = 0.0


def _decode_raw_screen(data):
    if len(data) < 12:
        return None
    width,height,pixel = struct.unpack_from("<III",data)
    if not (320 <= width <= 4096 and 180 <= height <= 4096 and pixel in {1,2}):
        return None
    header = len(data) - width*height*4
    if header not in {12,16}:
        return None
    rgba = np.frombuffer(data,dtype=np.uint8,offset=header).reshape(height,width,4)
    return cv2.cvtColor(rgba,cv2.COLOR_RGBA2BGR)


def _grab_view(timeout=8):
    global _RAW_SCREEN_SUPPORTED
    img = None
    if _RAW_SCREEN_SUPPORTED:
        # Transport errors are not evidence that raw capture is unsupported.
        # Never try a second capture on the guard's short deadline.
        out = _adb('exec-out','screencap','-d',str(DISPLAY),timeout=timeout)
        img = _decode_raw_screen(out.stdout)
        if img is None and timeout < 2:
            raise RuntimeError('ADB 原始截图格式无效')
    if img is None:
        out = _adb('exec-out','screencap','-p','-d',str(DISPLAY),timeout=timeout)
        img = cv2.imdecode(np.frombuffer(out.stdout,np.uint8),cv2.IMREAD_COLOR) if out.stdout else None
        if img is None:
            raise RuntimeError('ADB 截屏失败')
        _RAW_SCREEN_SUPPORTED = False
    return cv2.resize(img,(GW,GH),interpolation=cv2.INTER_AREA)


def _grab_main_view():
    """On a broken transport probe only this emulator; never restart a shared server."""
    global _CAPTURE_FAILURES, _NEXT_DEVICE_PROBE, _RAW_SCREEN_SUPPORTED
    try:
        if _CAPTURE_FAILURES >= 2:
            now = time.monotonic()
            if now < _NEXT_DEVICE_PROBE:
                raise RuntimeError(f'ADB {DEV} 等待设备恢复')
            _NEXT_DEVICE_PROBE = now + 4.0
            out = _adb('get-state', timeout=1.0)
            if out.stdout.strip() != b'device':
                raise RuntimeError(f'ADB {DEV} 未就绪')
            _RAW_SCREEN_SUPPORTED = True
        img = _grab_view(timeout=2.0)
    except RuntimeError:
        _CAPTURE_FAILURES += 1
        raise
    _CAPTURE_FAILURES = 0
    _NEXT_DEVICE_PROBE = 0.0
    return img


def _adb_shot(output, after=None, *a, **k):
    if after is not None:
        left=float(after)-wr.monotonic_shared()
        if left>0:
            time.sleep(min(left,1.0))
    with _SCREEN_CHANNEL:
        img = _grab_main_view()
    if not cv2.imwrite(str(output),img):
        raise RuntimeError('ADB 截屏文件无法写入')
    return wr.monotonic_shared()


from threading import Event, Lock
_SCREEN_CHANNEL = Lock()
_ADB_GUARD_PENDING = Event()
_guard_worker = None
_mac_capture = None
_live_pump = None


def _poll_adb():
    if _ADB_GUARD_PENDING.is_set() or not _SCREEN_CHANNEL.acquire(blocking=False):
        return None
    try:
        if _ADB_GUARD_PENDING.is_set():
            return None
        # Timestamp at request start: a slow transport cannot smuggle a
        # pre-action screen in as a post-action frame.
        stamp = wr.monotonic_shared()
        bgr = _grab_main_view()
    finally:
        _SCREEN_CHANNEL.release()
    return Captured(Image.fromarray(cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB)),stamp)


@timed("操作前截图与裁片", threshold=.0)
def _fresh_targets(intent, boxes):
    if _mac_capture is not None:
        return _guard_worker.request(lambda _: _mac_capture.target_bytes(
            intent, boxes, wait_for_producer=.24 if _live_pump is not None else 0.))
    def target_operation(grab):
        # Prioritize verification without running two ADB captures at once.
        # A busy or timed-out transport still cancels the action.
        _ADB_GUARD_PENDING.set()
        locked = False
        try:
            locked = (_SCREEN_CHANNEL.acquire(timeout=.15) if _live_pump is not None
                      else _SCREEN_CHANNEL.acquire(blocking=False))
            if not locked:
                raise TimeoutError("常规截图正在进行")
            bgr=grab(.62 if _live_pump is not None else .70)
        finally:
            if locked:
                _SCREEN_CHANNEL.release()
            _ADB_GUARD_PENDING.clear()
        if (bgr.shape[1],bgr.shape[0])!=intent.frame.size:
            raise ValueError("截图视口尺寸变化")
        # Convert the chosen patches only. No image file or second OCR.
        return tuple(np.ascontiguousarray(bgr[t:b,l:r,::-1]).tobytes()
                     for l,t,r,b in boxes)
    return _guard_worker.request(target_operation)


def _capture_after(output, after=None, *a, **k):
    if _mac_capture is not None:
        return _mac_capture.capture(output, after)
    return _adb_shot(output,after)


def _capture_view(output, after=None, box=None, *a, **k):
    if _mac_capture is not None:
        return _mac_capture.capture(output, after, after_max=k.get("after_max")),True
    return _adb_shot(output,after),True


def _px(pt):
    return int(pt[0] * DW), int(pt[1] * DH)


def _adb(*args, timeout):
    if "input" in args and not guard.backend_authorized():
        raise guard.ActionCancelled("ADB输入缺少操作前帧验证")
    try:
        return subprocess.run([ADB, '-s', DEV, *map(str, args)],
                              capture_output=True, check=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"ADB {args[0]} 失败: {exc}") from exc


def _input(label, *command):
    op=command[0]
    if op not in ("tap","swipe"):
        raise guard.ActionCancelled("未定义目标范围的按键/输入已取消")
    points=tuple((float(command[i])/DW,float(command[i+1])/DH)
                 for i in ((1,) if op=="tap" else (1,3)))
    origin=guard.active()
    executed=command
    audit={"label":label,"backend":"ADB","capture_backend":"mac" if _mac_capture is not None else "adb",
           "action":"click" if op=="tap" else "drag",
           "coordinate_space":"adb_display_pixels","input_viewport":(0,0,DW,DH)}
    if op=="swipe":
        audit["input_points_px"]=[(int(command[1]),int(command[2])),
                                  (int(command[3]),int(command[4]))]
        audit["duration_ms"]=int(command[5])
    def dispatch(*actual):
        nonlocal executed
        if actual:
            executed=("tap",*actual)
        return _adb("shell","input","-d",DISPLAY,*executed,timeout=5)
    try:
        if op=="tap":
            guard.send_click(points[0],_fresh_targets,(0,0,DW,DH),dispatch,audit=audit)
        else:
            guard.send(points,None,dispatch,audit=audit)
    except guard.ActionCancelled:
        wa._CLICK_GAP_OVERRIDE=None
        raise
    wa._LAST_INPUT_AT=wa.monotonic_shared()
    wa.record_sent_input(op, executed[1:], label=label, backend="ADB")
    # Input is sent before any disk logging; the evidence is still the original.
    wa.flush_pending_after_shot(allow_capture=False)
    if origin is not None:
        wa.save_action_shot("前", label, allow_capture=False,view=origin.frame)
    wa._LAST_ACTION_AT = wa.monotonic_shared()
    wa._LAST_ACTION_GAP = wa._CLICK_GAP_OVERRIDE if wa._CLICK_GAP_OVERRIDE is not None else wa.click_wait_seconds(label)
    wa._CLICK_GAP_OVERRIDE = None
    wa._PENDING_AFTER = (label, time.monotonic())
    wa._LAST_VIEW = None
    wa._LAST_CAPTURE = None
    return executed


def _talent_space(frame, proof, owner=None):
    label="选好天赋后按空格"
    def dispatch():
        _adb("shell","input","-d",DISPLAY,"keyevent",62,timeout=2)
        return True
    result=guard.send_scoped_shortcut(frame.view,proof,frame.rect,dispatch)
    if result:
        wa._LAST_INPUT_AT=wa.monotonic_shared()
        wa.record_sent_input("keyevent",[62],label=label,backend="ADB")
        wa.flush_pending_after_shot(allow_capture=False)
        wa.save_action_shot("前",label,allow_capture=False,view=frame.view)
        wa._LAST_ACTION_AT=wa.monotonic_shared()
        wa._LAST_ACTION_GAP=.10
        wa._PENDING_AFTER=(label,time.monotonic())
        wa._LAST_VIEW=None
        wa._LAST_CAPTURE=None
        print(f"{label}: ADB空格已发送",flush=True)
    return result


def _recovery_space(frame, owner=None):
    if _mac_capture is not None and not _mac_capture.owns_view(frame.view):
        return False

    def dispatch():
        _adb("shell","input","-d",DISPLAY,"keyevent",62,timeout=2)
        return True

    result=guard.send_recovery_space(frame.view,dispatch)
    if result:
        wa._LAST_INPUT_AT=wa.monotonic_shared()
        wa.record_sent_input("keyevent",[62],label="恢复空格",backend="ADB")
    return result


def _click_action(rect, point, label, execute=True, owner=None, detail='', wait=None, *a, **k):
    if not execute:
        return True
    x, y = _px(point)
    _,x,y=_input(label, "tap", x, y)
    print(f"{label}: ADB点击 ({x}, {y})", flush=True)
    return True


# 安卓端游戏不吃键盘（W 键实测"无变化"），且 ESC(keyevent 111) 会弹
# "是否退出游戏"确认框（2026-12-07 15:27 实际发生，差点被兜底"确定"点出去）。
# 按键一律改成语义等价的触屏动作，不认识的按键直接忽略。
_TAP_KEYS = {
    '\x1b': (0.15, 0.55),   # ESC=点空白关弹窗/预览（原"空格+ESC"语义）
    'w': (0.12, 0.92), 'W': (0.12, 0.92),   # W=升级按钮（左下角）
}


def _mouse(*arguments):
    """底层鼠标/键盘动作 → ADB。坐标是 2206x1380 标准空间像素。"""
    verb = str(arguments[0]) if arguments else ''
    label = getattr(wa, '_ACTION_SHOT_LABEL', '') or verb
    if verb == "click":
        xd,yd = _px((float(arguments[1]) / GW, float(arguments[2]) / GH))
        _,xd,yd=_input(label, "tap", xd, yd)
        print(f"{label}: ADB点击(_mouse) ({xd}, {yd})", flush=True)
        return "ok"
    if verb == "drag":
        x1,y1,x2,y2 = (float(arguments[q]) for q in (1,2,3,4))
        xd1,yd1 = _px((x1 / GW,y1 / GH))
        xd2,yd2 = _px((x2 / GW,y2 / GH))
        seconds = float(arguments[5]) if len(arguments) > 5 and arguments[5] not in (None,"") else .35
        _input(label, "swipe", xd1,yd1,xd2,yd2,int(seconds*1000))
        print(f"{label}: ADB拖拽(_mouse) ({xd1},{yd1})→({xd2},{yd2})", flush=True)
        return "ok"
    if verb == "keychar":
        ch = str(arguments[1]) if len(arguments) > 1 else ""
        tap = _TAP_KEYS.get(ch)
        if tap is not None:
            x,y = _px(tap)
            _,x,y=_input(label, "tap", x, y)
            print(f"{label}: ADB按键替代 {ch!r}→tap ({x}, {y})", flush=True)
        else:
            raise guard.ActionCancelled("未定位到快捷键对应的完整按钮")
        return "ok"
    # 查询类动词（windowat/frontmost/window/activate/scale/trusted）：返回宽松值
    if verb in ('windowat', 'frontmost', 'window'):
        return 'ADB游戏'
    return 'ok'


def _install():
    global _guard_worker, _mac_capture, _live_pump
    backend=os.environ.get("WANXIANQI_CAPTURE","mac").strip().lower()
    if backend == "mac":
        from wanxiangqi.mac_capture import MacGameCapture
        _mac_capture=MacGameCapture(wa.detect_game_box,(GW,GH))
        atexit.register(_mac_capture.close)
        previous_note=wa.note_frame_view
        def note_view(view):
            if getattr(view,'_wxq_mac_origin',None) is None:
                _mac_capture.tag_view(view,wa.last_capture_time())
            previous_note(view)
        wa.note_frame_view=note_view
        _guard_worker=guard.CaptureWorker(lambda: None, timeout=1.35)
    elif backend == "adb":
        _mac_capture=None
        _guard_worker=guard.CaptureWorker(_grab_view)
    else:
        raise ValueError("WANXIANQI_CAPTURE 只支持 mac 或 adb")
    wa._ADB_YIELD_ACTIONS = True
    wa._LIVE_TARGET_GUARD = True
    wr.capture_after = wa.capture_after = _capture_after
    wr.capture_view = wa.capture_view = _capture_view
    wa.click_action = _click_action
    wa.press_talent_space = _talent_space
    wa.press_recovery_space = _recovery_space
    wa._mouse = _mouse
    wa.display_scale = lambda *a, **k: 1.0
    wa.window_bounds = lambda *a, **k: (0.0, 0.0, float(GW), float(GH))
    wa.cached_game_box = lambda *a, **k: (0, 0, GW, GH)
    wa._require_executable = lambda *a, **k: None
    wa._require_on_game = lambda *a, **k: None
    wa._require_on_game_center = lambda *a, **k: None
    # 当前窗口位置与 Android 显示屏 无关，不要每帧抢焦点或等 macOS 前台。
    wa.frontmost_app = lambda: wa.WINDOW_OWNER
    wa._focus_window = lambda *a, **k: None
    wa.wait_frontmost = lambda *a, **k: True

    import wanxiangqi_strategy as ws
    if os.environ.get("WXQ_CAPTURE_QUEUE","1") != "0":
        _live_pump = LatestFramePump(_mac_capture.poll_latest if _mac_capture is not None
                                    else _poll_adb, clock=wr.monotonic_shared,
                                    max_age=1.2 if _mac_capture is not None else 2.1,
                                    logger=lambda text: print(text,flush=True))
        pump, backend_capture = _live_pump, _mac_capture
        def take_frame(not_before=0.):
            pump.start()
            shot = pump.take(not_before)
            if backend_capture is not None and not backend_capture.owns_view(shot.view):
                raise FramePending("截图助手已换代，旧队列帧不可识别")
            return shot
        ws._take_live_frame=take_frame
        atexit.register(pump.close)
    else:
        _live_pump=None
        ws._take_live_frame=None
    original_key = ws.Player.key

    def key(self, frame, action, label, detail="", *, verify=False):
        if action in {"blank", "blank_esc_first"} and ("天赋" in label or "资料弹窗" in label):
            if not self.overlay_attempt(frame, "talent"):
                return False
        if action == "ready":
            point = getattr(frame, "ready_touch_point", None)
            return bool(point and frame.state == ws.STATE_PREP
                        and self.click(frame,point,label,verify=verify))
        if action == "toggle_shop":
            if label not in {"展开商店", "收起商店"}:
                return False  # 局外、拍卖、天赋预览不按商店位置
            # Use the same recognized-frame toggle as the normal Player entry.
            return original_key(self, frame, action, label, detail, verify=verify)
        if action in {"refresh_shop","lock_shop"}:
            if frame.state not in {ws.STATE_PREP,ws.STATE_BATTLE} or not ws.shop_open(frame):
                return False
            point = wa.refresh_center(self.config) if action=="refresh_shop" else wa.shop_lock_center(self.config)
            return self.click(frame,point,label,verify=verify)
        if action == "upgrade":
            if frame.state not in {ws.STATE_PREP,ws.STATE_BATTLE} or not detail.removeprefix("费用 ").isdigit():
                return False
            region = wa.player_region(self.config,"upgrade_button",frame.view)
            x,y,w,h = region["xywh"]
            W,H=frame.view.size
            crop=frame.view.crop(tuple(round(v) for v in (x*W,y*H,(x+w)*W,(y+h)*H)))
            try:
                rows=wa.read_visible_texts({"upgrade_button":crop},cjk_only=False,dedupe=True)["upgrade_button"]
            except Exception:
                return False
            if not any("升级" in text.replace(" ","") for text,_,_ in rows):
                return False
            point=region_center(region)
            bbox=guard.from_xywh(region["xywh"])
            ws.action_regions.publish(frame,"player.upgrade",bbox,point=point,label=label)
            return self.click(frame,point,label+(f"（{detail}）" if detail else ""),verify=verify,target_bbox=bbox)
        if action == "round_info":
            return False  # Android 中没有已核验的回合情报触屏坐标
        return original_key(self, frame, action, label, detail, verify=verify)

    ws.Player.key = key
    return ws


if __name__ == "__main__":
    ws = _install()
    source="Mac 原生窗口" if _mac_capture is not None else "ADB"
    print(f"[启动bot_adb] 截图：{source}；点击/拖拽：ADB display {DISPLAY}", flush=True)
    sys.exit(ws.main(["--execute", *sys.argv[1:]]) or 0)
