"""In-memory task and share-link storage."""

import threading


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._next_id = 1
        self._shares = {}  # token digest -> (task id, expiry)
        self._shares_lock = threading.Lock()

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
        return self._tasks.pop(task_id, None) is not None

    def add_share(self, digest, task_id, expires_at, now):
        with self._shares_lock:
            self._shares = {d: s for d, s in self._shares.items() if now < s[1]}
            self._shares[digest] = (task_id, expires_at)

    def shared_task_id(self, digest, now):
        with self._shares_lock:
            share = self._shares.get(digest)
        return share[0] if share and now < share[1] else None

    def revoke_shares(self, task_id):
        with self._shares_lock:
            self._shares = {d: s for d, s in self._shares.items() if s[0] != task_id}
