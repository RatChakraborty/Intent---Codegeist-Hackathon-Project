"""In-memory task storage."""


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._deleted = {}  # kept until restart
        self._next_id = 1

    def add(self, task):
        task["id"] = self._next_id
        self._next_id += 1
        self._tasks[task["id"]] = task
        return task

    def get(self, task_id):
        return self._tasks.get(task_id)

    def all(self):
        return [task for _, task in sorted(self._tasks.items())]

    def all_deleted(self):
        return [task for _, task in sorted(self._deleted.items())]

    def delete(self, task_id):
        task = self._tasks.pop(task_id, None)
        if task is None:
            return False
        self._deleted[task_id] = task
        return True

    def restore(self, task_id):
        task = self._deleted.pop(task_id, None)
        if task is not None:
            self._tasks[task_id] = task
        return task
