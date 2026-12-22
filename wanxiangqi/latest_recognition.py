"""One pending screenshot and one consumable, timestamped battlefield result."""
from dataclasses import dataclass
from threading import Condition, Thread


@dataclass
class Result:
    stamp: float
    key: tuple
    value: object
    used: int = 0


class LatestRecognition:
    def __init__(self, recognize, *, on_error=lambda error: None):
        self._recognize = recognize
        self._on_error = on_error
        self._condition = Condition()
        self._pending = self._latest = None
        self._key = None
        self._epoch = 0
        self._last_submitted = float("-inf")
        self._closed = False
        self._thread = Thread(target=self._run, name="wxq-battlefield", daemon=True)
        self._thread.start()

    def scene(self, key):
        with self._condition:
            if key != self._key:
                self._key = key
                self._epoch += 1
                self._pending = self._latest = None

    def submit(self, stamp, key, value):
        with self._condition:
            if self._closed or key is None or key != self._key or stamp <= self._last_submitted:
                return
            self._last_submitted = stamp
            self._pending = self._epoch, stamp, key, value
            self._condition.notify()

    def take(self, *, newer_than, not_after, key):
        with self._condition:
            result = self._latest
            if (self._closed or result is None or result.used or key != self._key
                    or result.key != key or not newer_than <= result.stamp <= not_after):
                return None
            # Claim atomically. Even a failed/empty decision is never replayed.
            result.used = 1
            return result.value

    def _run(self):
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or self._pending is not None)
                if self._closed:
                    return
                epoch, stamp, key, value = self._pending
                self._pending = None
            try:
                result = self._recognize(value)
            except Exception as error:
                self._on_error(error)
                continue
            with self._condition:
                if not self._closed and self._epoch == epoch and result is not None:
                    self._latest = Result(stamp, key, result)

    def close(self):
        with self._condition:
            self._closed = True
            self._pending = self._latest = None
            self._condition.notify_all()
        self._thread.join(timeout=.5)


class StableRound:
    """Hold the last accepted round through missing or noisy HUD readings."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.value = self._candidate = None
        self._count = 0

    def read(self, raw):
        if type(raw) is not int or raw < 1 or self.value is not None and raw <= self.value:
            self._candidate, self._count = None,0
            return self.value
        if self.value is None:
            self.value=raw
            return self.value
        self._count = self._count+1 if raw==self._candidate else 1
        self._candidate=raw
        # Two consecutive readings for the next round; require more agreement
        # if the script really missed several rounds while the window was hidden.
        threshold=2 if raw==self.value+1 else 3
        if self._count>=threshold:
            self.value=raw
            self._candidate,self._count=None,0
        return self.value
