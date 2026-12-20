"""In-memory task and comment storage."""

import threading


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._next_id = 1
        self._comments = {}
        # Keeps the comment cap and task deletion consistent across server threads.
        self._lock = threading.Lock()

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
        with self._lock:
            self._comments.pop(task_id, None)
            return self._tasks.pop(task_id, None) is not None

    def add_comment(self, task_id, comment, limit):
        """Append the comment; False if the task already holds `limit` comments."""
        with self._lock:
            if task_id not in self._tasks:
                return True  # deleted meanwhile: the comment goes with the task
            comments = self._comments.setdefault(task_id, [])
            if len(comments) >= limit:
                return False
            comments.append(comment)
            return True

    def comments(self, task_id):
        with self._lock:
            return list(self._comments.get(task_id, []))
