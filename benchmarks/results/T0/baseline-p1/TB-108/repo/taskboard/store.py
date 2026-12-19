"""In-memory task storage."""


class TaskStore:
    def __init__(self):
        self._tasks = {}
        self._next_id = 1
        self._comments = {}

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
        self._comments.pop(task_id, None)
        return self._tasks.pop(task_id, None) is not None

    def add_comment(self, task_id, comment):
        comments = self._comments.setdefault(task_id, [])
        comment["id"] = len(comments) + 1
        comments.append(comment)
        return comment

    def comments(self, task_id):
        return list(self._comments.get(task_id, []))
