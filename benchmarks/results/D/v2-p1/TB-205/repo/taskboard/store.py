"""In-memory task storage."""

import threading


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._next_id = 1
        self._shares = {}  # token digest -> (task id, expiry)
        self._share_digests = {}  # task id -> its only live token digest
        self._share_lock = threading.Lock()

    def add(self, task):
        task["id"] = self._next_id
        self._next_id += 1
        self._tasks[task["id"]] = task
        return task

    def get(self, task_id):
        return self._tasks.get(task_id)

    def all(self):
        return [self._tasks[k] for k in sorted(self._tasks)]

    def delete(self, task_id):
        with self._share_lock:
            self._shares.pop(self._share_digests.pop(task_id, None), None)
        return self._tasks.pop(task_id, None) is not None

    def set_share(self, task_id, digest, expires_at):
        """Store a share link, replacing any earlier one for the task."""
        with self._share_lock:
            self._shares.pop(self._share_digests.get(task_id), None)
            self._share_digests[task_id] = digest
            self._shares[digest] = (task_id, expires_at)

    def get_share(self, digest):
        return self._shares.get(digest)
