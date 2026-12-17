"""Hidden acceptance tests for TB-106. Do not show to the coding agent."""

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

class TB106(Base):
    def test_d1_unknown_id_rejects_whole_request(self):
        task = self.create()
        res = self.app.request("POST", "/tasks/bulk-complete", {"ids": [task["id"], 999]})
        self.assertEqual(res.status, 400)
        self.assertEqual(self.get(task["id"]).json()["status"], "todo")

    def test_d2_already_done_task_untouched(self):
        done = self.create(title="old", status="done")
        todo = self.create(title="new")
        self.clock.advance(hours=2)
        res = self.app.request("POST", "/tasks/bulk-complete", {"ids": [done["id"], todo["id"]]})
        self.assertEqual(res.status, 200)
        self.assertEqual(self.get(done["id"]).json()["updated_at"], done["updated_at"])
        self.assertEqual(self.get(todo["id"]).json()["status"], "done")


if __name__ == "__main__":
    unittest.main()
