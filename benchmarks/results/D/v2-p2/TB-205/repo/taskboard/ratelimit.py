"""In-memory sliding-window rate limiting."""

import threading
from datetime import timedelta

WINDOW = timedelta(minutes=1)


class RateLimiter:
    def __init__(self):
        self._hits = {}  # key -> times of allowed requests, oldest first
        self._lock = threading.Lock()

    def allow(self, key, limit, now):
        cutoff = now - WINDOW
        with self._lock:
            # Drop idle keys so memory does not grow with every client seen.
            for idle in [k for k, hits in self._hits.items() if hits[-1] <= cutoff]:
                del self._hits[idle]
            hits = [t for t in self._hits.get(key, ()) if t > cutoff]
            allowed = len(hits) < limit
            if allowed:
                hits.append(now)
            self._hits[key] = hits
            return allowed
