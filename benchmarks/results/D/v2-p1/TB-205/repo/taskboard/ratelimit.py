"""Fixed-window, in-memory rate limiting."""

import threading


class RateLimiter:
    def __init__(self, limit, window):
        self.limit = limit
        self.window = window
        self._hits = {}  # key -> (window start, count)
        self._lock = threading.Lock()

    def allow(self, key, now):
        with self._lock:
            # Drop finished windows so the table cannot grow without bound.
            self._hits = {k: v for k, v in self._hits.items() if now - v[0] < self.window}
            start, count = self._hits.get(key, (now, 0))
            if count >= self.limit:
                return False
            self._hits[key] = (start, count + 1)
            return True
