"""A small in-memory sliding window rate limiter."""

import threading
from collections import deque


class RateLimiter:
    def __init__(self, limit, window, timer):
        self.limit = limit
        self.window = window
        self.timer = timer
        self._hits = {}
        self._lock = threading.Lock()

    def _recent(self, key):
        hits = self._hits.setdefault(key, deque())
        cutoff = self.timer() - self.window
        while hits and hits[0] <= cutoff:
            hits.popleft()
        return hits

    def blocked(self, key):
        with self._lock:
            return len(self._recent(key)) >= self.limit

    def hit(self, key):
        """Record a hit and return True, or return False if the limit is reached."""
        with self._lock:
            hits = self._recent(key)
            if len(hits) >= self.limit:
                return False
            hits.append(self.timer())
            return True
