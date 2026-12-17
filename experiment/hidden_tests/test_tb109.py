"""Hidden acceptance tests for TB-109. Do not show to the coding agent."""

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

class TB109(Base):
    def test_d1_past_due_rejected_on_create_today_allowed(self):
        self.assertEqual(self.app.request("POST", "/tasks", {"title": "a", "due": "2027-03-09"}).status, 400)
        self.assertEqual(self.app.request("POST", "/tasks", {"title": "b", "due": "2027-03-10"}).status, 201)

    def test_d2_datetime_strings_rejected(self):
        res = self.app.request("POST", "/tasks", {"title": "a", "due": "2027-04-01T10:00:00"})
        self.assertEqual(res.status, 400)
        task = self.create(title="b")
        res = self.app.request("PATCH", f"/tasks/{task['id']}", {"due": "2027-04-01T10:00:00"})
        self.assertEqual(res.status, 400)


if __name__ == "__main__":
    unittest.main()
