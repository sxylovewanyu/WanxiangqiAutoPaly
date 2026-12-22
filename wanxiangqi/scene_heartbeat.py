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


@dataclass(frozen=True)
class BattlefieldSample:
    captured_at: float
    scene: Scene
    data: dict


class SceneHeartbeat:
    def __init__(self, classify, board_check, *, interval=2., max_age=3.4,
                 clock=monotonic, log=print, read_battlefield=None, battlefield_check=None,
                 wake_on_change=False):
        self._classify = classify
        self._board_check = board_check
        self._read_battlefield = read_battlefield
        self._battlefield_check = battlefield_check or board_check
        self._sample = None
        self._battlefield = None
        self._interval = interval
        self._max_age = max_age
        self._clock = clock
        self._log = log
        self._stop = Event()
        self._wake = Event()
        self._wake_on_change = wake_on_change
        self._lock = Lock()
        self._worker = None
        self._epoch = 0
        self._latest = None
        self._result = None
        self._enabled = False
        self._change_pending = False
        self._scene_update = None

    def _start_locked(self):
        if self._worker is None:
            self._worker = Thread(target=self._run, name="wxq-scene-heartbeat", daemon=True)
            self._worker.start()

    def seed(self, view, stamp, scene):
        # Cache eligibility is stricter than observation; an unknown shop
        # must not prevent a confirmed board from reporting HP/phase.
        if not self._board_check(scene):
            if self._read_battlefield is None or not self._battlefield_check(scene):
                self.reset()
                return
            with self._lock:
                if self._stop.is_set():
                    return
                if self._enabled:
                    self._epoch += 1
                    self._enabled = self._change_pending = False
                    self._latest = self._result = self._battlefield = None
                self._sample = (view, stamp)
                self._start_locked()
            return
        snap = Published(stamp, scene, signature(view))
        with self._lock:
            if not self._enabled and not self._stop.is_set():
                self._epoch += 1
                self._enabled = True
                self._latest = None
                self._result = snap
                self._sample = (view, stamp) if self._read_battlefield is not None else None
                self._battlefield = None
                self._change_pending = False
                self._start_locked()

    def reset(self):
        with self._lock:
            self._epoch += 1
            self._enabled = False
            self._latest = self._result = self._sample = self._battlefield = None
            self._change_pending = False

    def signal_change(self, view, stamp):
        """Treat a current-frame marker mismatch as a scene change too."""
        with self._lock:
            if not self._enabled or self._result is None or stamp < self._result.captured_at:
                return
            newly_pending = not self._change_pending
            self._change_pending = True
            self._battlefield = None
            if self._latest is None or stamp >= self._latest[1]:
                self._latest = (view, stamp)
            if newly_pending and self._wake_on_change:
                self._wake.set()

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
                    self._latest = self._result = self._sample = self._battlefield = None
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
                    self._battlefield = None
                    if self._wake_on_change:
                        self._wake.set()
                    return "hold", None
                if self._read_battlefield is not None and (self._sample is None or stamp > self._sample[1]):
                    self._sample = (view, stamp)
                return "cached", snap.scene

    def accept_current(self, view, stamp, scene):
        """Supersede an older pending job only with independent current-frame proof."""
        if not self._board_check(scene):
            return False
        snap = Published(stamp,scene,signature(view))
        with self._lock:
            if (self._stop.is_set() or not self._enabled or not self._change_pending
                    or (self._result is not None and stamp < self._result.captured_at)):
                return False
            self._epoch += 1  # an in-flight older classifier cannot overwrite this result
            self._result = snap
            self._change_pending = False
            self._latest = None
            self._battlefield = None
            self._sample = (view,stamp) if self._read_battlefield is not None else None
            return True

    @staticmethod
    def _scene_key(scene):
        return (scene.state,(scene.screen or {}).get("name"),getattr(scene.rule,"shop_open",None))

    def take_scene_update(self):
        """Poll the latest background notification without waiting or taking its targets."""
        with self._lock:
            scene, self._scene_update = self._scene_update, None
            return scene

    def latest_battlefield(self):
        """Timestamped read-only result for diagnostics, never an input target."""
        with self._lock:
            result = self._battlefield
            if result is not None and self._clock() - result.captured_at <= self._max_age:
                return result
            return None

    def _tick(self):
        with self._lock:
            changed = self._change_pending
            epoch = self._epoch
            item = self._latest if changed else self._sample
            cache_enabled = self._enabled
            if not item or (not cache_enabled and self._read_battlefield is None):
                return
            if not changed:
                self._sample = None
        view, stamp = item
        if self._clock() - stamp > self._max_age:
            return
        start = self._clock()
        try:
            current = view.copy()
            scene = self._classify(current)
            snap = Published(stamp, scene, signature(current))
        except Exception as exc:
            self._log(f"状态心跳尚未确认：{exc}")
            return
        on_board = self._battlefield_check(scene)
        with self._lock:
            if epoch != self._epoch or self._stop.is_set():
                return
            if not changed and self._change_pending:
                return
            if cache_enabled:
                previous = self._result.scene if self._result is not None else None
                if previous is not None and self._scene_key(previous) != self._scene_key(scene):
                    self._scene_update = scene
                self._result = snap
                self._latest = None
                self._change_pending = False
            if self._sample is not None and self._sample[1] <= stamp:
                self._sample = None
            if not on_board:
                self._battlefield = None
        self._log(f"耗时[局内状态心跳识别]:{self._clock()-start:.3f}秒")
        if not on_board or self._read_battlefield is None:
            return
        start = self._clock()
        try:
            data = self._read_battlefield(current, scene)
        except Exception as exc:
            with self._lock:
                if epoch == self._epoch:
                    self._battlefield = None
            self._log(f"阿离战场读取失败：{exc}")
            return
        with self._lock:
            if (epoch != self._epoch or self._change_pending or self._stop.is_set()
                    or self._clock()-stamp > self._max_age):
                return
            self._battlefield = BattlefieldSample(stamp, scene, data)
        self._log(f"阿离战场识别：{data.get('state', {}).get('phase')}，第{scene.round}回合，"
                  f"血量 {data.get('health')}，能量 {data.get('energy')}，"
                  f"商店 {(data.get('shop') or {}).get('state')}，"
                  f"耗时 {(self._clock()-start)*1000:.1f} ms")

    def _run(self):
        due = monotonic() + self._interval
        while not self._stop.is_set():
            self._wake.wait(max(0., due - monotonic()))
            self._wake.clear()
            if self._stop.is_set():
                break
            self._tick()
            now = monotonic()
            if now >= due:
                # An early transition wake never creates another queued timer tick.
                due += (int((now-due)/self._interval) + 1) * self._interval

    def close(self):
        self._stop.set()
        self._wake.set()
        self.reset()
        if self._worker is not None:
            self._worker.join(timeout=.2)
