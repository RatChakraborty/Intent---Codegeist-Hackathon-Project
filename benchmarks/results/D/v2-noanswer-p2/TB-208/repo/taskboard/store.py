"""In-memory task storage."""


import threading


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._next_id = 1
        self._lock = threading.Lock()  # the server handles requests in threads

    def add(self, task):
        with self._lock:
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
