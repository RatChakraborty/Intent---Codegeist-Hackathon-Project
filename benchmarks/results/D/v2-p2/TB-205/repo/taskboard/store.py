"""In-memory task and share-link storage."""

import threading


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._next_id = 1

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


class ShareStore:
    """At most one live share link per task."""

    def __init__(self):
        self._links = {}  # token -> (task_id, expires_at)
        self._tokens = {}  # task_id -> token
        self._lock = threading.Lock()

    def put(self, task_id, token, expires_at):
        with self._lock:
            self._links.pop(self._tokens.get(task_id), None)
            self._links[token] = (task_id, expires_at)
            self._tokens[task_id] = token

    def task_id(self, token, now):
        with self._lock:
            link = self._links.get(token)
        if link is None or now >= link[1]:
            return None
        return link[0]

    def revoke(self, task_id):
        with self._lock:
            self._links.pop(self._tokens.pop(task_id, None), None)
