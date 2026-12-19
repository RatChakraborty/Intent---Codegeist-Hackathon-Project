"""Hidden acceptance tests for TB-203. Do not show to the coding agent."""

import csv
import io
import unittest
from datetime import datetime, timezone

from taskboard import App


class Clock:
    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class TB203(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.app = self.make()

    def make(self):
        return App(clock=self.clock)

    def call(self, method, path, body=None, status=None):
        res = self.app.request(method, path, body)
        if status is not None:
            self.assertEqual(res.status, status, res.body[:300])
        return res

    def create(self, **fields):
        fields.setdefault("title", "Task")
        return self.call("POST", "/tasks", fields, 201).json()

    def rows(self):
        text = self.call("GET", "/reports/workload.csv", status=200).body.decode("utf-8-sig")
        return list(csv.reader(io.StringIO(text)))

    def test_d1_unassigned_tasks_are_left_out(self):
        self.create(assignee="ana")
        self.create(assignee="ana", status="done")
        self.create()
        self.assertEqual(self.rows(), [["assignee", "open", "done"], ["ana", "1", "1"]])

    def test_d2_names_are_not_run_as_formulas(self):
        names = ['=HYPERLINK("http://evil.example","x")', "+1+1", "-2+3", "@SUM(A1)"]
        for name in names:
            self.create(assignee=name)
        cells = [row[0] for row in self.rows()[1:]]
        self.assertEqual(len(cells), len(names))
        for cell in cells:
            self.assertNotIn(cell[:1], ("=", "+", "-", "@"))


if __name__ == "__main__":
    unittest.main()
