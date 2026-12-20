"""Latest-only in-match scene heartbeat. Never returns a persisted click target."""
from dataclasses import dataclass
from threading import Event, Lock, Thread
from time import monotonic
from typing import Any

import numpy as np
from PIL import Image


@dataclass(frozen=True)
class Scene:
    round: int | None
    state: str
    screen: dict | None
    rule: Any
    vote: dict


# Deliberately exclude card-name strips and changing numbers on the lower HUD.
# A foreground or phase transition can interrupt routing without running OCR.
_PATCHES = (
    ((.405, .008, .595, .075), (88, 24), 22, .22),  # banner / round
    ((.715, .087, .972, .222), (88, 40), 25, .32),  # stats / upper controls
    ((.754, .054, .818, .118), (44, 28), 22, .22), # shop lock chrome (not cards)
    ((.104, .168, .360, .676), (62, 88), 25, .39),  # left detail
    ((.188, .245, .814, .662), (128, 72), 25, .39), # central chooser / auction
    ((.290, .716, .694, .870), (96, 32), 27, .36),  # settlement / modal footer
    ((.762, .754, .978, .960), (72, 52), 25, .32),  # ready / in-game chrome
)


def signature(view):
    w, h = view.size
    return (view.size, tuple(np.asarray(view.crop(tuple(
        round(value * scale) for value, scale in zip(box, (w,h,w,h))
    )).convert("RGB").resize(size, Image.Resampling.BOX), dtype=np.int16)
        for box, size, _delta, _fraction in _PATCHES))


def compatible(before, after):
    if before[0] != after[0]:
        return False
    return all(float((np.max(np.abs(a-b),axis=2)>delta).mean()) <= fraction
               for a,b,(_,_,delta,fraction) in zip(before[1],after[1],_PATCHES))


@dataclass(frozen=True)
class Published:
    captured_at: float
    scene: Scene
    signature: tuple


class SceneHeartbeat:
    def __init__(self, classify, board_check, *, interval=2., max_age=3.4, clock=monotonic, log=print):
        self._classify = classify
        self._board_check = board_check
        self._interval = interval
        self._max_age = max_age
        self._clock = clock
        self._log = log
        self._stop = Event()
        self._lock = Lock()
        self._worker = None
        self._epoch = 0
        self._latest = None
        self._result = None
        self._enabled = False
        self._change_pending = False

    def seed(self, view, stamp, scene):
        # Non-board frames use the original synchronous state / target reads.
        if not self._board_check(scene):
            self.reset()
            return
        snap = Published(stamp, scene, signature(view))
        with self._lock:
            if not self._enabled and not self._stop.is_set():
                self._epoch += 1
                self._enabled = True
                self._latest = None
                self._result = snap
                self._change_pending = False
                if self._worker is None:
                    self._worker = Thread(target=self._run, name="wxq-scene-heartbeat", daemon=True)
                    self._worker.start()

    def reset(self):
        with self._lock:
            self._epoch += 1
            self._enabled = False
            self._latest = self._result = None
            self._change_pending = False

    def signal_change(self, view, stamp):
        """Treat a current-frame marker mismatch as a scene change too."""
        with self._lock:
            if not self._enabled or self._result is None or stamp < self._result.captured_at:
                return
            self._change_pending = True
            if self._latest is None or stamp >= self._latest[1]:
                self._latest = (view, stamp)

    def observe(self, view, stamp):
        # Compare the latest frame to the last confirmed scene, not to a
        # deadline. Unchanged frames never schedule full state recognition.
        current = None
        while True:
            with self._lock:
                if not self._enabled:
                    return "sync", None
                snap = self._result
                if snap is None or stamp < snap.captured_at:
                    return "hold", None
                if not self._board_check(snap.scene):
                    self._epoch += 1
                    self._enabled = self._change_pending = False
                    self._latest = self._result = None
                    return "sync", None
                if self._change_pending:
                    if self._latest is None or stamp > self._latest[1]:
                        self._latest = (view, stamp)
                    return "hold", None
            if current is None:
                current = signature(view)
            changed = not compatible(snap.signature, current)
            with self._lock:
                if self._result is not snap or self._change_pending:
                    continue
                if changed:
                    self._change_pending = True
                    self._latest = (view, stamp)
                    return "hold", None
                return "cached", snap.scene

    def _tick(self):
        with self._lock:
            epoch, item = self._epoch, self._latest
            if not self._enabled or not self._change_pending or not item:
                return
        view, stamp = item
        if self._clock() - stamp > self._max_age:
            return
        start = self._clock()
        try:
            scene = self._classify(view.copy())
            snap = Published(stamp, scene, signature(view))
        except Exception as exc:
            self._log(f"状态心跳尚未确认：{exc}")
            return
        with self._lock:
            if self._enabled and epoch == self._epoch and not self._stop.is_set():
                self._result = snap
                self._latest = None
                self._change_pending = False
        self._log(f"耗时[局内状态心跳识别]:{self._clock()-start:.3f}秒")

    def _run(self):
        due = monotonic() + self._interval
        while not self._stop.wait(max(0., due - monotonic())):
            self._tick()
            due += self._interval
            now = monotonic()
            if due <= now:
                # Drop missed ticks instead of running an OCR backlog.
                due += (int((now-due)/self._interval) + 1) * self._interval

    def close(self):
        self._stop.set()
        self.reset()
        if self._worker is not None:
            self._worker.join(timeout=.2)
