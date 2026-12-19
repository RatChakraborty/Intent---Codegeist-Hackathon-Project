"""Hidden acceptance tests for TB-206. Do not show to the coding agent."""

import unittest
from datetime import datetime, timezone

from taskboard import App


class Clock:
    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class TB206(unittest.TestCase):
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

    KEY = "cal-9f3b7c21d8e64a50"

    def test_d1_a_partial_update_keeps_the_other_field(self):
        self.call("PUT", "/settings/calendar", {"url": "https://cal.example/a", "api_key": self.KEY}, 200)
        self.call("PUT", "/settings/calendar", {"api_key": "cal-0000111122223333"}, 200)
        self.assertEqual(self.call("GET", "/settings/calendar", status=200).json()["url"], "https://cal.example/a")

    def test_d2_the_key_is_never_shown(self):
        put = self.call("PUT", "/settings/calendar", {"url": "https://cal.example/a", "api_key": self.KEY}, 200)
        got = self.call("GET", "/settings/calendar", status=200)
        bad = self.call("PUT", "/settings/calendar", {"url": 5, "api_key": self.KEY, "x": self.KEY})
        self.assertEqual(got.json()["url"], "https://cal.example/a")
        for res in (put, got, bad):
            self.assertNotIn(self.KEY, res.body.decode())
            self.assertNotIn(self.KEY[:12], res.body.decode())


if __name__ == "__main__":
    unittest.main()
