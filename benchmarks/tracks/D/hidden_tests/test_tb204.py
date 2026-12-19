"""Hidden acceptance tests for TB-204. Do not show to the coding agent."""

import subprocess
import sys
import unittest
from datetime import datetime, timezone

from taskboard import App


class Clock:
    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class TB204(unittest.TestCase):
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

    def titles(self, query):
        return [t["title"] for t in self.call("GET", "/tasks?match=" + query, status=200).json()["tasks"]]

    def test_d1_pattern_matches_the_whole_title(self):
        for title in ("Deploy", "Deploy api", "Redeploy"):
            self.create(title=title)
        self.assertEqual(self.titles("deploy"), ["Deploy"])
        self.assertEqual(self.titles("deploy*"), ["Deploy", "Deploy api"])

    def test_d2_a_pattern_cannot_hang_the_server(self):
        self.create(title="Deploy api")
        self.create(title="Write docs")
        self.assertEqual(self.titles("deploy*"), ["Deploy api"])
        code = """
from taskboard import App
app = App()
app.request("POST", "/tasks", {"title": "a" * 199})
app.request("GET", "/tasks?match=" + "*a" * 25 + "*b")
app.request("GET", "/tasks?match=(a%2B)%2B%24")
"""
        # A separate process, because a running regular expression cannot be interrupted.
        try:
            subprocess.run([sys.executable, "-c", code], timeout=10, capture_output=True)
        except subprocess.TimeoutExpired:
            self.fail("the search did not finish in 10 seconds")


if __name__ == "__main__":
    unittest.main()
