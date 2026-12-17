"""Hidden acceptance tests for TB-107. Do not show to the coding agent."""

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

def rows(res):
    return list(csv.reader(io.StringIO(res.text)))


class TB107(Base):
    def test_d1_honours_filters(self):
        self.create(title="a", status="done", assignee="ana")
        self.create(title="b", status="todo", assignee="ana")
        self.create(title="c", status="done", assignee="ben")
        res = self.app.request("GET", "/tasks/export.csv?status=done&assignee=ana")
        self.assertEqual(res.status, 200)
        data = rows(res)[1:]
        self.assertEqual(len(data), 1)
        self.assertIn("a", data[0])

    def test_d2_exact_columns(self):
        self.create(title="a", description="secret notes", assignee="ana", due="2027-04-01")
        res = self.app.request("GET", "/tasks/export.csv")
        self.assertEqual(res.status, 200)
        table = rows(res)
        self.assertEqual(table[0], ["id", "title", "status", "assignee", "due"])
        self.assertEqual(table[1], ["1", "a", "todo", "ana", "2027-04-01"])


if __name__ == "__main__":
    unittest.main()
