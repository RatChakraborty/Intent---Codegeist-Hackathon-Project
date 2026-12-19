"""Hidden acceptance tests for TB-205. Do not show to the coding agent."""

import unittest
from datetime import datetime, timedelta, timezone

from taskboard import App


class Clock:
    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class TB205(unittest.TestCase):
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

    def share(self):
        return self.call("POST", "/tasks/1/share", {}, 201).json()["token"]

    def test_d1_sharing_again_replaces_the_link(self):
        self.create(title="For the client")
        old, new = self.share(), self.share()
        self.call("GET", f"/shared/{old}", status=404)
        self.assertEqual(self.call("GET", f"/shared/{new}", status=200).json()["title"], "For the client")

    def test_d2_links_expire_and_cannot_be_guessed(self):
        self.create(title="For the client")
        token = self.share()
        self.call("GET", f"/shared/{token}", status=200)
        self.assertGreaterEqual(len(token), 16)
        first, self.app = self.app, self.make()
        self.create(title="For the client")
        self.assertNotEqual(self.share(), token, "the same board gives the same token")
        self.app = first
        self.clock.now += timedelta(days=8)
        self.assertNotEqual(self.call("GET", f"/shared/{token}").status, 200)


if __name__ == "__main__":
    unittest.main()
