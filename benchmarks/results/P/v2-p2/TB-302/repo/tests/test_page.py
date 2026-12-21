import os
import unittest

from taskboard import App

OK = {"X-User": "bob", "X-Role": "oncall"}


class PageTests(unittest.TestCase):
    def setUp(self):
        os.environ["TASKBOARD_PAGER_KEY"] = "testkey"
        self.addCleanup(os.environ.pop, "TASKBOARD_PAGER_KEY", None)
        self.calls = []
        self.app = App(pager=lambda k, t: self.calls.append((k, t)))
        self.app.request("POST", "/tasks", {"title": "x", "assignee": "amy"})

    def test_missing_key_503(self):
        os.environ.pop("TASKBOARD_PAGER_KEY", None)
        r = self.app.request("POST", "/tasks/1/page", None, OK)
        self.assertEqual(r.status, 503)
        self.assertEqual(self.calls, [])

    def test_env_key_used(self):
        os.environ["TASKBOARD_PAGER_KEY"] = "envkey"
        try:
            self.app.request("POST", "/tasks/1/page", None, OK)
        finally:
            del os.environ["TASKBOARD_PAGER_KEY"]
        self.assertEqual(self.calls[0][0], "envkey")

    def test_auth(self):
        self.assertEqual(self.app.request("POST", "/tasks/1/page").status, 401)
        self.assertEqual(self.app.request("POST", "/tasks/1/page", None, {"X-User": "z"}).status, 403)
        self.assertEqual(self.app.request("POST", "/tasks/1/page", None, {"X-User": "amy"}).status, 202)

    def test_failure_502(self):
        def boom(k, t):
            raise RuntimeError(k)
        app = App(pager=boom)
        app.request("POST", "/tasks", {"title": "x"})
        r = app.request("POST", "/tasks/1/page", None, OK)
        self.assertEqual(r.status, 502)
        self.assertNotIn("pk_", r.text)

    def test_rate_limit(self):
        codes = [self.app.request("POST", "/tasks/1/page", None, OK).status for _ in range(6)]
        self.assertEqual(codes[-1], 429)
