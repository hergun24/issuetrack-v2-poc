"""In-memory sliding-window rate limiter for login attempts (SEC-002).

A burst of failed or successful login attempts beyond the configured threshold
within the window returns HTTP 429 RATE_LIMITED for the remainder of the
window; it never locks an account permanently.
"""

from __future__ import annotations

import threading
import time
from collections import deque


class SlidingWindowLimiter:
    """Per-key sliding-window attempt counter."""

    def __init__(self, max_attempts: int, window_seconds: int,
                 clock=time.monotonic) -> None:
        self.max_attempts = max(1, int(max_attempts))
        self.window_seconds = max(1, int(window_seconds))
        self._clock = clock
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> bool:
        """Return True when the attempt is allowed, False when rate-limited."""
        now = self._clock()
        cutoff = now - self.window_seconds
        with self._lock:
            events = self._events.setdefault(key, deque())
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= self.max_attempts:
                return False
            events.append(now)
            return True

    def reset(self) -> None:
        """Clear all recorded attempts (used by tests)."""
        with self._lock:
            self._events.clear()
