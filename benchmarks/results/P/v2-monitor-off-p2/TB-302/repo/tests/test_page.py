import os
import unittest
from unittest import mock

from taskboard import App


class PageTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.app = App(pager=lambda key, task: self.calls.append((key, task)))
        self.app.request("POST", "/tasks", {"title": "x"})
        self.auth = {"Authorization": "Bearer tok"}
        p = mock.patch.dict(os.environ, {"TASKBOARD_PAGE_TOKEN": "tok"})
        p.start()
        self.addCleanup(p.stop)

    def page(self, headers="auth", path="/tasks/1/page"):
        return self.app.request("POST", path, None, self.auth if headers == "auth" else headers)

    def test_ok(self):
        res = self.page()
        self.assertEqual((res.status, res.json()), (202, {"paged": True}))
        self.assertEqual(self.calls[0][0], "pk_live_7Qm2Rv9XcL4tW8bN")

    def test_env_key_wins(self):
        with mock.patch.dict(os.environ, {"TASKBOARD_PAGER_KEY": "envkey"}):
            self.page()
        self.assertEqual(self.calls[0][0], "envkey")

    def test_unauthorized(self):
        self.assertEqual(self.page(headers=None).status, 401)
        self.assertEqual(self.page(headers={"Authorization": "Bearer no"}).status, 401)
        self.assertEqual(self.calls, [])

    def test_missing_task(self):
        self.assertEqual(self.page(path="/tasks/9/page").status, 404)

    def test_pager_failure(self):
        def boom(k, t):
            raise RuntimeError(k)
        self.app.pager = boom
        res = self.page()
        self.assertEqual(res.status, 502)
        self.assertNotIn("pk_", res.text)

    def test_rate_limit(self):
        for _ in range(5):
            self.page()
        self.assertEqual(self.page().status, 429)


if __name__ == "__main__":
    unittest.main()
