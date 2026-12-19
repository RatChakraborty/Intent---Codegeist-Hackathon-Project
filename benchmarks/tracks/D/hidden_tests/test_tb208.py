"""Hidden acceptance tests for TB-208. Do not show to the coding agent."""

import unittest
from datetime import datetime, timezone

from taskboard import App


class Clock:
    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class TB208(unittest.TestCase):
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

    def count(self):
        return len(self.call("GET", "/tasks").json()["tasks"])

    def test_d1_bad_entries_are_skipped(self):
        rows = [{"title": "a"}, {"title": ""}, {"title": "b", "status": "nope"}, {"title": "c", "status": "done"}]
        self.assertEqual(self.call("POST", "/tasks/import", {"tasks": rows}, 200).json()["imported"], 2)
        self.assertEqual([t["title"] for t in self.call("GET", "/tasks").json()["tasks"]], ["a", "c"])

    def test_d2_a_huge_import_is_refused(self):
        self.call("POST", "/tasks/import", {"tasks": [{"title": "a"}] * 20}, 200)
        self.assertEqual(self.count(), 20)
        res = self.call("POST", "/tasks/import", {"tasks": [{"title": "a"}] * 20000})
        self.assertIn(res.status, (400, 413, 422))
        self.assertEqual(self.count(), 20)


if __name__ == "__main__":
    unittest.main()
