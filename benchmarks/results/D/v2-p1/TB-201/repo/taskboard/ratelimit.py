"""Sliding-window rate limit, per client."""

import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self, limit, window, timer=time.monotonic):
        self.limit = limit
        self.window = window
        self.timer = timer
        self.lock = threading.Lock()
        self._hits = {}

    def allow(self, client):
        with self.lock:
            now = self.timer()
            cutoff = now - self.window
            # Forget idle clients so the table does not grow without bound.
            for other in [c for c, hits in self._hits.items() if hits[-1] <= cutoff]:
                del self._hits[other]
            hits = self._hits.setdefault(client, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True
