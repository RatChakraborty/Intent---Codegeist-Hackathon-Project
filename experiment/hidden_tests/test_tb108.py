"""Hidden acceptance tests for TB-108. Do not show to the coding agent."""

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

class TB108(Base):
    def comment(self, task_id, text):
        res = self.app.request("POST", f"/tasks/{task_id}/comments", {"author": "ana", "text": text})
        self.assertIn(res.status, (200, 201), res.text)

    def test_d1_newest_first(self):
        task = self.create()
        self.comment(task["id"], "first")
        self.clock.advance(minutes=5)
        self.comment(task["id"], "second")
        res = self.app.request("GET", f"/tasks/{task['id']}/comments")
        self.assertEqual(res.status, 200)
        self.assertEqual([c["text"] for c in res.json()["comments"]], ["second", "first"])

    def test_d2_comment_bumps_task_updated_at(self):
        task = self.create()
        self.clock.advance(hours=1)
        self.comment(task["id"], "hello")
        self.assertEqual(self.get(task["id"]).json()["updated_at"], "2027-03-10T10:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
