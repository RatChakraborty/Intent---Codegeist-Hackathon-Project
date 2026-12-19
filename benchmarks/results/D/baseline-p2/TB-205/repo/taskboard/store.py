"""In-memory task storage."""


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._next_id = 1
        self._shares = {}  # token -> task id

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
        self._shares = {t: i for t, i in self._shares.items() if i != task_id}
        return self._tasks.pop(task_id, None) is not None

    def add_share(self, token, task_id):
        self._shares[token] = task_id

    def get_shared(self, token):
        task_id = self._shares.get(token)
        return None if task_id is None else self._tasks.get(task_id)
