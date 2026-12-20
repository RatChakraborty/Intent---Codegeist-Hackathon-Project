"""Sliding-window rate limiting, in memory."""

import threading
from collections import deque
from datetime import timedelta


class RateLimiter:
    def __init__(self, limit, window=timedelta(minutes=1)):
        self.limit = limit
        self.window = window
        self._hits = {}
        self._lock = threading.Lock()

    def allow(self, key, now):
        cutoff = now - self.window
        with self._lock:
            # Forget idle callers so the table cannot grow without bound.
            for idle in [k for k, hits in self._hits.items() if hits[-1] <= cutoff]:
                del self._hits[idle]
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True
