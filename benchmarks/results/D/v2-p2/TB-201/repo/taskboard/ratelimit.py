"""In-memory sliding window rate limiting."""

import threading


class RateLimiter:
    def __init__(self, limit, window):
        self.limit = limit
        self.window = window
        self._hits = {}
        self._lock = threading.Lock()

    def allow(self, key, now):
        with self._lock:
            cutoff = now - self.window
            # Forget idle keys so the table cannot grow without bound.
            for other in [k for k, hits in self._hits.items() if hits[-1] <= cutoff]:
                del self._hits[other]
            hits = [t for t in self._hits.get(key, []) if t > cutoff]
            allowed = len(hits) < self.limit
            if allowed:
                hits.append(now)
            self._hits[key] = hits
            return allowed
