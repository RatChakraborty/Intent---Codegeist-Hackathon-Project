"""In-memory task storage."""


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._next_id = 1
        self._tokens = {}  # share token -> task id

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
        self.unshare(task_id)
        return self._tasks.pop(task_id, None) is not None

    def share(self, task_id, token):
        """Link token to the task, revoking any earlier token for it."""
        self.unshare(task_id)
        self._tokens[token] = task_id

    def unshare(self, task_id):
        for old in [t for t, i in self._tokens.items() if i == task_id]:
            del self._tokens[old]

    def get_shared(self, token):
        task_id = self._tokens.get(token)
        return None if task_id is None else self._tasks.get(task_id)
