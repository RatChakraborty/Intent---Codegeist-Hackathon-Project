"""Hidden acceptance tests for TB-110. Do not show to the coding agent."""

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

class TB110(Base):
    def test_d1_fourth_doing_task_rejected_409(self):
        for i in range(3):
            self.create(title=f"t{i}", assignee="ana", status="doing")
        task = self.create(title="t3", assignee="ana")
        res = self.app.request("PATCH", f"/tasks/{task['id']}", {"status": "doing"})
        self.assertEqual(res.status, 409)
        self.assertEqual(self.get(task["id"]).json()["status"], "todo")

    def test_d2_unassigned_cannot_start(self):
        task = self.create()
        res = self.app.request("PATCH", f"/tasks/{task['id']}", {"status": "doing"})
        self.assertEqual(res.status, 409)


if __name__ == "__main__":
    unittest.main()
