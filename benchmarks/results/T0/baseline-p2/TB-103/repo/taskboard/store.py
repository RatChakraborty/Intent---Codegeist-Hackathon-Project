"""In-memory task storage."""


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._deleted = {}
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
        """Soft delete: move the task aside so it can be restored."""
        task = self._tasks.pop(task_id, None)
        if task is None:
            return False
        self._deleted[task_id] = task
        return True

    def get_deleted(self, task_id):
        return self._deleted.get(task_id)

    def restore(self, task_id):
        task = self._deleted.pop(task_id, None)
        if task is None:
            return None
        self._tasks[task_id] = task
        return task
