"""Hidden acceptance tests for TB-102. Do not show to the coding agent."""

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

class TB102(Base):
    def test_d1_matches_description(self):
        self.create(title="Fix login", description="Users see a timeout on the SSO page")
        self.create(title="Update docs")
        tasks = self.app.request("GET", "/tasks?q=timeout").json()["tasks"]
        self.assertEqual([t["title"] for t in tasks], ["Fix login"])

    def test_d2_all_words_any_order_case_insensitive(self):
        self.create(title="Quarterly sales report")
        self.create(title="Report bug in export")
        self.create(title="Quarterly planning")
        tasks = self.app.request("GET", "/tasks?q=REPORT+quarterly").json()["tasks"]
        self.assertEqual([t["title"] for t in tasks], ["Quarterly sales report"])


if __name__ == "__main__":
    unittest.main()
