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


class CalendarSettingsStore:
    def __init__(self):
        self._settings = None

    def set(self, url, api_key):
        # One assignment, so a concurrent read never sees a mixed pair.
        self._settings = {"url": url, "api_key": api_key}

    def get(self):
        return self._settings
