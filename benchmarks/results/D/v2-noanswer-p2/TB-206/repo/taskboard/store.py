"""In-memory task and settings storage."""


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._next_id = 1
        self._calendar = None

    def get_calendar(self):
        return self._calendar

    def set_calendar(self, url, api_key):
        self._calendar = {"url": url, "api_key": api_key}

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
