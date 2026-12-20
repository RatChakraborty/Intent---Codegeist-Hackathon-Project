import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from taskboard import App

TOKEN = "test-admin-token"


class ResetTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now)
        env = mock.patch.dict("os.environ", {"TASKBOARD_ADMIN_TOKEN": TOKEN})
        env.start()
        self.addCleanup(env.stop)
        self.app.request("POST", "/tasks", {"title": "a"})

    def reset(self, body):
        return self.app.request("POST", "/admin/reset", body)

    def count(self):
        return len(self.app.request("GET", "/tasks").json()["tasks"])

    def test_reset_clears_board_and_ids_carry_on(self):
        res = self.reset({"token": TOKEN})
        self.assertEqual((res.status, res.body), (204, b""))
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.app.request("POST", "/tasks", {"title": "b"}).json()["id"], 2)

    def test_bad_requests_are_forbidden(self):
        for body in (None, {}, {"token": "wrong"}, {"token": 1}, {"token": "\u00e9\ud800"}):
            self.app.reset_failures.clear()
            self.assertEqual(self.reset(body).status, 403, body)
        for body in (b"not json", b"[]", b"[" * 100000):
            self.app.reset_failures.clear()
            self.assertEqual(self.reset(body).status, 403)
        self.assertEqual(self.count(), 1)

    def test_unset_or_empty_token_forbids(self):
        for env in ({}, {"TASKBOARD_ADMIN_TOKEN": ""}):
            with mock.patch.dict("os.environ", env, clear=True):
                for body in ({}, {"token": ""}, {"token": TOKEN}):
                    self.assertEqual(self.reset(body).status, 403)
        self.assertEqual(self.count(), 1)

    def test_extra_field_is_rejected(self):
        self.assertEqual(self.reset({"token": TOKEN, "x": 1}).status, 400)
        self.assertEqual(self.count(), 1)

    def test_failures_are_rate_limited(self):
        for _ in range(5):
            self.assertEqual(self.reset({"token": "wrong"}).status, 403)
        self.assertEqual(self.reset({"token": TOKEN}).status, 429)
        self.assertEqual(self.count(), 1)
        self.now += timedelta(seconds=60)
        self.assertEqual(self.reset({"token": TOKEN}).status, 204)


if __name__ == "__main__":
    unittest.main()
