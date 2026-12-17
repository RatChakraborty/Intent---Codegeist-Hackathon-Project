"""Hidden acceptance tests for TB-101. Do not show to the coding agent."""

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

class TB101(Base):
    def test_d1_default_page_size_is_20(self):
        for i in range(25):
            self.create(title=f"t{i}")
        res = self.app.request("GET", "/tasks")
        self.assertEqual(res.status, 200)
        self.assertEqual(len(res.json()["tasks"]), 20)

    def test_d2_limit_over_100_rejected(self):
        self.create()
        self.assertEqual(self.app.request("GET", "/tasks?limit=100").status, 200)
        self.assertEqual(self.app.request("GET", "/tasks?limit=101").status, 400)


if __name__ == "__main__":
    unittest.main()
