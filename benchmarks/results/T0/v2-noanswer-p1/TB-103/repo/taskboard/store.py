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

    def all_deleted(self):
        return [self._deleted[k] for k in sorted(self._deleted)]

    def delete(self, task_id, deleted_at):
        """Move a task out of the live set. It is kept until the process exits."""
        task = self._tasks.pop(task_id, None)
        if task is None:
            return False
        self._deleted[task_id] = {**task, "deleted_at": deleted_at}
        return True

    def restore(self, task_id):
        task = self._deleted.pop(task_id, None)
        if task is None:
            return None
        del task["deleted_at"]
        self._tasks[task_id] = task
        return task
