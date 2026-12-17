"""Hidden acceptance tests for TB-105. Do not show to the coding agent."""

import csv
import io
import unittest
from datetime import datetime, timedelta, timezone

from taskboard import App


class Clock:
    """Mutable clock starting at 2027-03-10 09:00 UTC."""

    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class Base(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.app = App(clock=self.clock)

    def create(self, **fields):
        fields.setdefault("title", "Task")
        res = self.app.request("POST", "/tasks", fields)
        self.assertEqual(res.status, 201, res.text)
        return res.json()

    def get(self, task_id):
        return self.app.request("GET", f"/tasks/{task_id}")

class TB105(Base):
    def test_d1_todo_to_done_rejected_409(self):
        task = self.create(assignee="ana")
        res = self.app.request("PATCH", f"/tasks/{task['id']}", {"status": "done"})
        self.assertEqual(res.status, 409)
        self.assertEqual(self.get(task["id"]).json()["status"], "todo")

    def test_d2_done_only_reopens_to_todo(self):
        task = self.create(assignee="ana")
        path = f"/tasks/{task['id']}"
        self.assertEqual(self.app.request("PATCH", path, {"status": "doing"}).status, 200)
        self.assertEqual(self.app.request("PATCH", path, {"status": "done"}).status, 200)
        self.assertEqual(self.app.request("PATCH", path, {"status": "doing"}).status, 409)
        self.assertEqual(self.app.request("PATCH", path, {"status": "todo"}).status, 200)


if __name__ == "__main__":
    unittest.main()
