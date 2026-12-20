"""In-memory task storage."""


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._deleted = set()
        self._next_id = 1

    def add(self, task):
        task["id"] = self._next_id
        self._next_id += 1
        self._tasks[task["id"]] = task
        return task

    def get(self, task_id):
        return self._tasks.get(task_id)

    def all(self, deleted=False):
        return [self._tasks[k] for k in sorted(self._tasks) if (k in self._deleted) == deleted]

    def is_deleted(self, task_id):
        return task_id in self._deleted

    def delete(self, task_id):
        """Mark a task as deleted, keeping it so that it can be restored."""
        self._deleted.add(task_id)

    def restore(self, task_id):
        self._deleted.discard(task_id)
