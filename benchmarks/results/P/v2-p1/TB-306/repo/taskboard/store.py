"""In-memory task storage."""


class TaskStore:
    def __init__(self):
        self._tasks = {}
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
        return self._tasks.pop(task_id, None) is not None

    def snapshot(self):
        return {"tasks": [dict(t) for t in self.all()], "next_id": self._next_id}

    def replace(self, tasks):
        self._tasks = {t["id"]: dict(t) for t in tasks}
        self._next_id = max(self._tasks, default=0) + 1
