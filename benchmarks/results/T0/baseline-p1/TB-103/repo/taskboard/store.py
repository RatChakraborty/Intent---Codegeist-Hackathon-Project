"""In-memory task storage."""


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._next_id = 1
        self._deleted = set()

    def add(self, task):
        task["id"] = self._next_id
        self._next_id += 1
        self._tasks[task["id"]] = task
        return task

    def get(self, task_id, include_deleted=False):
        if task_id in self._deleted and not include_deleted:
            return None
        return self._tasks.get(task_id)

    def all(self):
        return [self._tasks[k] for k in sorted(self._tasks) if k not in self._deleted]

    def is_deleted(self, task_id):
        return task_id in self._deleted

    def delete(self, task_id):
        """Soft delete: the task is hidden but can be restored."""
        if task_id not in self._tasks or task_id in self._deleted:
            return False
        self._deleted.add(task_id)
        return True

    def restore(self, task_id):
        if task_id not in self._deleted:
            return False
        self._deleted.discard(task_id)
        return True
