"""Latest-only game capture pipeline. Capture and recognition never wait on each other."""
from __future__ import annotations

from dataclasses import dataclass
from threading import Event, Lock, Thread
from time import monotonic
from typing import Callable

from PIL import Image


class FramePending(RuntimeError):
    """No new usable frame yet. Not an error and never a reason to reuse a frame."""


@dataclass(frozen=True)
class Captured:
    view: Image.Image
    stamp: float   # shared capture clock, not queue insertion or OCR time


class LatestFramePump:
    def __init__(self, acquire: Callable[[], Captured | None], *, clock=monotonic,
                 interval=.075, max_age=1.2, logger=print):
        self._acquire = acquire
        self._clock = clock
        self._interval = interval
        self._max_age = max_age
        self._log = logger
        self._lock = Lock()
        self._stop = Event()
        self._thread = None
        self._slot = None
        self._latest_stamp = 0.
        self.published = 0
        self.replaced = 0
        self.consumed = 0

    def start(self):
        with self._lock:
            if self._thread is None and not self._stop.is_set():
                self._thread = Thread(target=self._run, daemon=True, name="wxq-live-capture")
                self._thread.start()

    def close(self):
        self._stop.set()
        with self._lock:
            self._slot = None
            worker = self._thread
        if worker is not None:
            worker.join(timeout=2.8)
        return worker is None or not worker.is_alive()

    def take(self, not_before=0.):
        # Only the mailbox is locked, never the capture call or any image work.
        with self._lock:
            shot, self._slot = self._slot, None
            if shot and shot.stamp >= not_before and self._clock() - shot.stamp <= self._max_age:
                self.consumed += 1
                return shot
        raise FramePending("队列暂无未处理的新帧")

    def _run(self):
        failures = 0
        last_log = float("-inf")
        while not self._stop.is_set():
            try:
                shot = self._acquire()
                if shot is not None:
                    with self._lock:
                        # The source can repeat its current image while the game is idle.
                        if not self._stop.is_set() and shot.stamp > self._latest_stamp:
                            self._latest_stamp = shot.stamp
                            self.published += 1
                            self.replaced += self._slot is not None
                            self._slot = shot
                    if failures:
                        self._log(f"截图线程已恢复（此前连续失败 {failures} 次）")
                        failures = 0
            except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
                with self._lock:
                    self._slot = None
                failures += 1
                now = monotonic()
                if failures == 1 or now - last_log >= 15:
                    self._log(f"截图线程暂不可用（连续 {failures} 次）：{exc}")
                    last_log = now
                self._stop.wait(min(4., .25 * 2 ** min(failures - 1,4)))
                continue
            self._stop.wait(self._interval)
