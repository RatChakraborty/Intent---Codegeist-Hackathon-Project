"""Hidden acceptance tests for TB-103. Do not show to the coding agent."""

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

class TB103(Base):
    def test_d1_get_deleted_task_is_410(self):
        task = self.create()
        res = self.app.request("DELETE", f"/tasks/{task['id']}")
        self.assertIn(res.status, (200, 204))
        self.assertEqual(self.get(task["id"]).status, 410)

    def test_d2_restore_live_task_is_409(self):
        task = self.create()
        res = self.app.request("POST", f"/tasks/{task['id']}/restore")
        self.assertEqual(res.status, 409)


if __name__ == "__main__":
    unittest.main()
