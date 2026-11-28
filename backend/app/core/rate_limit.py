from collections import deque
from collections.abc import Hashable
from math import ceil
from threading import Lock
from time import monotonic


class SlidingWindowRateLimiter:
    """Thread-safe, process-local sliding-window limiter."""

    def __init__(self, *, limit: int, window_seconds: float) -> None:
        if limit < 1 or window_seconds <= 0:
            raise ValueError("Rate limit and window must be positive.")
        self.limit = limit
        self.window_seconds = window_seconds
        self._requests: dict[Hashable, deque[float]] = {}
        self._lock = Lock()
        self._next_cleanup_at = 0.0

    def retry_after(self, key: Hashable) -> int | None:
        now = monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if now >= self._next_cleanup_at:
                self._requests = {
                    existing_key: timestamps
                    for existing_key, timestamps in self._requests.items()
                    if timestamps and timestamps[-1] > cutoff
                }
                self._next_cleanup_at = now + self.window_seconds
            timestamps = self._requests.setdefault(key, deque())
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if len(timestamps) >= self.limit:
                return max(1, ceil(timestamps[0] + self.window_seconds - now))
            timestamps.append(now)
            return None

    def clear(self) -> None:
        with self._lock:
            self._requests.clear()
            self._next_cleanup_at = 0.0
