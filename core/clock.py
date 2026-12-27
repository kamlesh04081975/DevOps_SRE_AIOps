"""Time source. The demo clock runs faster than real time (default: 1 s = 1 min)."""
import threading
import time


class DemoClock:
    def __init__(self, scale=60.0, stage_seconds=1.0, start=None):
        self.scale, self.stage_seconds = scale, stage_seconds
        self._real, self._start = time.time(), max(start or 0, time.time())

    def now(self):
        return self._start + (time.time() - self._real) * self.scale

    def stage_pause(self):
        time.sleep(self.stage_seconds)


class ManualClock:
    """For tests and recordings: moves only when told to."""
    def __init__(self, start=1_800_000_000.0, stage_minutes=1):
        self.t, self.step, self._lock = start, stage_minutes * 60, threading.Lock()

    def now(self):
        return self.t

    def advance(self, minutes):
        with self._lock:
            self.t += minutes * 60

    def stage_pause(self):
        self.advance(self.step / 60)
