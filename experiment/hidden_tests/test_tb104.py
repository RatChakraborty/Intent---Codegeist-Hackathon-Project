"""Hidden acceptance tests for TB-104. Do not show to the coding agent."""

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

class TB104(Base):
    def test_d1_due_today_not_overdue_yesterday_overdue(self):
        today = self.create(title="today", due="2027-03-10")
        late = self.create(title="late", due="2027-03-09")
        self.assertIs(self.get(today["id"]).json()["overdue"], False)
        self.assertIs(self.get(late["id"]).json()["overdue"], True)

    def test_d2_done_task_never_overdue(self):
        task = self.create(due="2027-01-01", status="done")
        self.assertIs(self.get(task["id"]).json()["overdue"], False)
        listed = self.app.request("GET", "/tasks").json()["tasks"][0]
        self.assertIs(listed["overdue"], False)


if __name__ == "__main__":
    unittest.main()
