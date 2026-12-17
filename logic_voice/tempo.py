"""MIDI Clock tempo follower. 24 clocks equal one quarter note."""

from __future__ import annotations

import threading
from collections import deque


class TempoTracker:
    def __init__(self, fallback_bpm: float = 120.0, window: int = 24) -> None:
        if fallback_bpm <= 0:
            raise ValueError("fallback bpm must be positive")
        self.fallback_bpm = float(fallback_bpm)
        self.bpm: float | None = None
        self._last: float | None = None
        self._intervals: deque[float] = deque(maxlen=window)
        self._lock = threading.Lock()

    def reset_clock_gap(self) -> None:
        """Drop the pending interval after a transport stop, and keep the last BPM."""
        with self._lock:
            self._last = None
            self._intervals.clear()

    def observe_clock(self, time_seconds: float) -> float | None:
        with self._lock:
            if self._last is not None:
                interval = time_seconds - self._last
                # About 12 BPM .. 625 BPM. Gaps (stop/seek) reset the window.
                if 0.004 <= interval <= 0.2:
                    self._intervals.append(interval)
                else:
                    self._intervals.clear()
            self._last = time_seconds
            if len(self._intervals) >= 8:
                average = sum(self._intervals) / len(self._intervals)
                self.bpm = 60.0 / (average * 24.0)
            return self.bpm

    def current_bpm(self) -> float:
        with self._lock:
            return self.bpm if self.bpm is not None else self.fallback_bpm
