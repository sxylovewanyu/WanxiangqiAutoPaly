"""Exclusive in-match scan handoff: the caller never captures while the scanner owns the game."""
from threading import Condition, Event, Thread


class BattlefieldScanner:
    """A single in-flight scan request, no historical or duplicate results.

    The strategy caller waits for its result, then owns the frame until it
    finishes its action. The scan callback may loop through combat frames
    without waking the caller. Unknown screens are returned with raw pixels.
    """
    def __init__(self, scan):
        self._scan = scan
        self._condition = Condition()
        self._stop = Event()
        self._requested = False
        self._result = None
        self._thread = Thread(target=self._run, daemon=True, name="wxq-battlefield-owner")
        self._thread.start()

    def take(self):
        with self._condition:
            if self._stop.is_set():
                raise RuntimeError("战场线程已停止")
            if self._requested or self._result is not None:
                raise RuntimeError("战场扫描重复请求")
            self._requested = True
            self._condition.notify_all()
            while self._result is None and not self._stop.is_set():
                self._condition.wait(timeout=.2)
            if self._result is None:
                raise RuntimeError("战场线程已停止")
            value, error = self._result
            self._result = None
            if error is not None:
                raise error
            return value

    def _run(self):
        while not self._stop.is_set():
            with self._condition:
                self._condition.wait_for(lambda: self._requested or self._stop.is_set())
                if self._stop.is_set():
                    break
            try:
                value, error = self._scan(self._stop), None
            except Exception as exc:
                value, error = None, exc
            with self._condition:
                self._requested = False
                if not self._stop.is_set():
                    self._result = (value, error)
                self._condition.notify_all()

    def close(self):
        self._stop.set()
        with self._condition:
            self._condition.notify_all()
        self._thread.join(timeout=2.0)
