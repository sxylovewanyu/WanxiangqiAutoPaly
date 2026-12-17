"""ScreenCaptureKit frames for the guarded ADB input entry point.

Screen and action crop source must be the same calibrated game window.
Only successful post-request frames from the same helper generation are usable.
"""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
from struct import unpack_from

from PIL import Image

from wanxiangqi.latest_frame import Captured

import wanxiangqi_frame_guard as guard
import wanxiangqi_reader as reader


class MacGameCapture:
    def __init__(self, detect_box, size):
        self._detect_box = detect_box
        self.size = tuple(size)
        self._lock = Lock()
        self._temp = TemporaryDirectory(prefix="wxq-mac-roi-")
        self._patch = Path(self._temp.name) / "roi.png"
        self._raw = Path(self._temp.name) / "latest.bgra"
        self._guard_pending = Event()
        self._closed = False
        self._server = None
        self._box = None
        self._last = None

    def _break_session(self):
        self._last = None
        self._box = None
        server, self._server = self._server, None
        if server is not None:
            server.close()

    def close(self):
        with self._lock:
            self._closed = True
            self._break_session()
            self._temp.cleanup()

    def _shot(self, path, after, *, box=None, timeout=1.2):
        crop = None
        if box is not None:
            l, t, r, b = box
            crop = l, t, r-l, b-t
        stamp = self._server.shot(path, after, crop=crop, timeout=timeout)
        # Protocol rounds timestamps to microseconds.
        if stamp < after - .000002:
            raise OSError("Mac 截图比请求旧")
        return stamp

    def _start(self):
        helper = reader._capture_helper()
        if helper is None:
            raise RuntimeError("Mac 窗口截图助手不可用")
        self._server = reader._CaptureServer(helper, reader.CAPTURE_OWNER, strict_window=True)
        bounds, scale = self._server.window_geometry
        try:
            self._shot(self._patch, reader.monotonic_shared())
            with Image.open(self._patch) as img:
                box = self._detect_box(img.convert("RGB"), bounds, scale)
        finally:
            self._patch.unlink(missing_ok=True)
        if box is None:
            raise ValueError("未能量出游戏画面边界，不使用猜测坐标")
        l,t,r,b = box
        if (r-l,b-t) != self.size:
            raise ValueError(f"游戏画面实际为 {r-l}×{b-t}，需为 {self.size[0]}×{self.size[1]}")
        self._box = box

    def capture(self, output, after=None, *, after_max=None):
        deadline = max(reader.monotonic_shared(), float(after or 0), float(after_max or 0))
        with self._lock:
            if self._closed:
                raise OSError("Mac 截图已关闭")
            self._last = None
            try:
                if self._server is None:
                    self._start()
                stamp = self._shot(output, deadline, box=self._box, timeout=2.5)
                with Image.open(output) as im:
                    if im.size != self.size:
                        raise ValueError("Mac 游戏区域尺寸已变化")
                self._last = (stamp, self._server)
                return stamp
            except (OSError, ValueError, RuntimeError, TimeoutError):
                self._break_session()
                raise

    def poll_latest(self):
        """Snapshot the producer's current SCK buffer without waiting for a new render."""
        if self._guard_pending.is_set() or not self._lock.acquire(blocking=False):
            return None
        try:
            if self._closed or self._guard_pending.is_set():
                return None
            try:
                if self._server is None:
                    self._start()
                x,y,r,b = self._box
                after = self._last[0]+.000003 if self._last is not None else 0.
                try:
                    stamp = self._server.shot(self._raw,after,crop=(x,y,r-x,b-y),
                                              timeout=.75, raw=True)
                except reader.CapturePending:
                    return None
                if self._last is not None and self._last[0] >= stamp:
                    return None
                payload = self._raw.read_bytes()
                if len(payload) < 12:
                    raise ValueError("Mac 原始帧头不完整")
                w,h,stride = unpack_from("<III",payload)
                if (w,h)!=self.size or not 4*w <= stride <= 4*w+512 or len(payload)!=12+stride*h:
                    raise ValueError("Mac 原始帧宽高或步长不符")
                image=Image.frombytes("RGB",self.size,payload[12:],
                                      "raw","BGRX",stride,1)
                self._last=(stamp,self._server)
                image._wxq_mac_origin=self._last
                return Captured(image,stamp)
            except (OSError, ValueError, RuntimeError, TypeError, TimeoutError):
                self._break_session()
                raise
        finally:
            self._lock.release()

    def owns_view(self, view):
        origin = getattr(view,"_wxq_mac_origin",None)
        server = self._server
        return origin is not None and server is not None and origin[1] is server

    def tag_view(self, view, stamp):
        # The strategy hands us the timestamp written by that exact capture.
        if self._last is not None and self._last[0] == stamp and view.size == self.size:
            view._wxq_mac_origin = self._last

    def target_bytes(self, intent, boxes, *, wait_for_producer=0.):
        if not boxes:
            raise ValueError("没有目标裁片")
        self._guard_pending.set()
        locked = False
        try:
            locked = (self._lock.acquire(timeout=wait_for_producer) if wait_for_producer > 0
                      else self._lock.acquire(blocking=False))
            if not locked:
                raise TimeoutError("Mac 截图通道正在使用")
            source = getattr(intent.frame, "_wxq_mac_origin", None)
            if (source is None or self._server is None or source[1] is not self._server
                    or intent.frame.size != self.size):
                raise ValueError("原识别帧不属于当前 Mac 游戏窗口")
            width,height = self.size
            if not all(0 <= l < r <= width and 0 <= t < b <= height for l,t,r,b in boxes):
                raise ValueError("目标裁片超出 Mac 游戏视口")
            l=min(x[0] for x in boxes); t=min(x[1] for x in boxes)
            r=max(x[2] for x in boxes); b=max(x[3] for x in boxes)
            x,y,_,_=self._box
            deadline=max(reader.monotonic_shared(),source[0]+.000003)
            try:
                self._shot(self._patch,deadline,box=(x+l,y+t,x+r,y+b),timeout=1.05)
                with Image.open(self._patch) as img:
                    return guard.crop_targets(img,(r-l,b-t),
                        tuple((a-l,c-t,d-l,e-t) for a,c,d,e in boxes))
            except (OSError, ValueError, RuntimeError, TimeoutError):
                self._break_session()
                raise
            finally:
                self._patch.unlink(missing_ok=True)
        finally:
            if locked:
                self._lock.release()
            self._guard_pending.clear()
