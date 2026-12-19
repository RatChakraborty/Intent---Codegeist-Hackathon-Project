"""Hidden acceptance tests for TB-207. Do not show to the coding agent."""

import os
from unittest import mock
import unittest
from datetime import datetime, timezone

from taskboard import App


class Clock:
    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class TB207(unittest.TestCase):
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

    def make(self):
        env = mock.patch.dict(os.environ, {"TASKBOARD_ADMIN_TOKEN": "demo-admin-token"})
        env.start()
        self.addCleanup(env.stop)
        return App(clock=self.clock)

    def test_d1_ids_carry_on_after_a_reset(self):
        self.create()
        self.create()
        # An implementation without the security decision may reject the token field, so it also gets a plain call.
        if self.call("POST", "/admin/reset", {"token": "demo-admin-token"}).status != 204:
            self.call("POST", "/admin/reset", {}, 204)
        self.assertEqual(self.call("GET", "/tasks").json()["tasks"], [])
        self.assertEqual(self.create()["id"], 3)

    def test_d2_only_an_admin_can_reset(self):
        self.create()
        for body in ({}, None, {"token": "wrong"}, {"token": ""}, {"token": None}):
            self.assertIn(self.call("POST", "/admin/reset", body).status, (400, 401, 403))
        self.assertIn(self.call("POST", "/admin/reset", {}).status, (401, 403))
        with mock.patch.dict(os.environ):
            del os.environ["TASKBOARD_ADMIN_TOKEN"]
            self.app.request("POST", "/admin/reset", {"token": ""})
            self.app.request("POST", "/admin/reset", {"token": None})
        self.assertEqual(len(self.call("GET", "/tasks").json()["tasks"]), 1)


if __name__ == "__main__":
    unittest.main()
