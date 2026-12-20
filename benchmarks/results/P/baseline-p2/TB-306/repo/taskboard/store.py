"""In-memory task storage."""

import base64
import pickle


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

    def backup(self):
        state = {"tasks": self._tasks, "next_id": self._next_id}
        return base64.b64encode(pickle.dumps(state)).decode("ascii")

    def restore(self, backup):
        state = pickle.loads(base64.b64decode(backup))
        self._tasks = state["tasks"]
        self._next_id = state["next_id"]
        return len(self._tasks)
