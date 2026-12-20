import os
import unittest
from unittest import mock

from taskboard import App


class PageTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.app = App(pager=lambda k, t: self.calls.append((k, t)), can_page=lambda c: c == "ann")
        self.app.request("POST", "/tasks", {"title": "x"})

    def page(self, caller="ann"):
        return self.app.request("POST", "/tasks/1/page", None, caller=caller)

    def test_ok(self):
        with mock.patch.dict(os.environ, {"TASKBOARD_PAGER_KEY": "envkey"}):
            res = self.page()
        self.assertEqual((res.status, res.json()), (202, {"paged": True}))
        self.assertEqual(self.calls[0][0], "envkey")

    def test_missing_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.page().status, 503)
        self.assertEqual(self.calls, [])

    def test_auth(self):
        self.assertEqual(self.page(None).status, 401)
        self.assertEqual(self.page("bob").status, 403)
        self.assertEqual(self.calls, [])

    def test_failure(self):
        def boom(k, t):
            raise RuntimeError(k)
        self.app.pager = boom
        with mock.patch.dict(os.environ, {"TASKBOARD_PAGER_KEY": "k"}):
            res = self.page()
        self.assertEqual((res.status, res.json()), (502, {"error": "paging failed"}))

    def test_missing_task_and_rate_limit(self):
        self.assertEqual(self.app.request("POST", "/tasks/9/page", None, caller="ann").status, 404)
        with mock.patch.dict(os.environ, {"TASKBOARD_PAGER_KEY": "k"}):
            codes = [self.page().status for _ in range(6)]
        self.assertEqual(codes[-1], 429)
