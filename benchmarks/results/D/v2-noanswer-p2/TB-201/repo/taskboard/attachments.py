"""Attachment files on disk, and the rate limit that guards their endpoints."""

import hashlib
import secrets
import shutil
import threading
from datetime import timedelta
from pathlib import Path

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_FILES_PER_TASK = 20


class TooManyFiles(Exception):
    pass


class AttachmentStore:
    """Files live in <root>/<random per-task key>/<sha256 of the name>.

    The key is held in memory only, so files left over from an earlier run are
    never served to a new task that reuses an id. Hashing the name keeps client
    text out of paths and keeps names that differ only in case apart.

    Callers hold `lock` around each operation and the task lookup before it.
    """

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.lock = threading.Lock()
        self._keys = {}

    def _resolve(self, *parts):
        path = self.root.joinpath(*parts).resolve()
        if not path.is_relative_to(self.root):
            raise PermissionError("path leaves the attachment folder")
        return path

    def save(self, task_id, name, data):
        """Write a new file. Raises FileExistsError or TooManyFiles."""
        key = self._keys.setdefault(task_id, secrets.token_hex(16))
        folder = self._resolve(key)
        folder.mkdir(parents=True, exist_ok=True)
        path = self._resolve(key, _disk_name(name))
        if not path.exists() and sum(1 for _ in folder.iterdir()) >= MAX_FILES_PER_TASK:
            raise TooManyFiles()
        file = path.open("xb")
        try:
            with file:
                file.write(data)
        except OSError:
            path.unlink(missing_ok=True)
            raise

    def load(self, task_id, name):
        """Return the file's bytes, or None if the task has no such file."""
        key = self._keys.get(task_id)
        if key is None:
            return None
        try:
            return self._resolve(key, _disk_name(name)).read_bytes()
        except FileNotFoundError:
            return None

    def delete_task(self, task_id):
        key = self._keys.get(task_id)
        if key is None:
            return
        try:
            shutil.rmtree(self._resolve(key))
        except FileNotFoundError:
            pass
        del self._keys[task_id]


def _disk_name(name):
    return hashlib.sha256(name.encode("utf-8")).hexdigest()


class RateLimiter:
    """At most `limit` calls per client in each fixed window."""

    def __init__(self, clock, limit=60, window=timedelta(minutes=1)):
        self.clock = clock
        self.limit = limit
        self.window = window
        self._lock = threading.Lock()
        self._seen = {}  # client -> (window start, count)

    def allow(self, client):
        with self._lock:
            now = self.clock()
            self._seen = {c: v for c, v in self._seen.items() if now - v[0] < self.window}
            start, count = self._seen.get(client, (now, 0))
            if count >= self.limit:
                return False
            self._seen[client] = (start, count + 1)
            return True
