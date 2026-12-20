"""In-memory task storage."""

import secrets


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._storage_keys = {}  # kept apart from tasks so responses never include them
        self._next_id = 1

    def add(self, task):
        task["id"] = self._next_id
        self._next_id += 1
        self._tasks[task["id"]] = task
        self._storage_keys[task["id"]] = secrets.token_hex(16)
        return task

    def get(self, task_id):
        return self._tasks.get(task_id)

    def all(self):
        return [self._tasks[k] for k in sorted(self._tasks)]

    def storage_key(self, task_id):
        """Random per task, so a reused id never sees an earlier run's files."""
        return self._storage_keys[task_id]

    def delete(self, task_id):
        self._storage_keys.pop(task_id, None)
        return self._tasks.pop(task_id, None) is not None
