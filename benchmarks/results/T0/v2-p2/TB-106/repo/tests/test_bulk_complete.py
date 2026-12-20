import json
import os
import threading
import unittest
import urllib.request
from datetime import timedelta
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

from .test_baseline import fixed_clock

PATH = "/tasks/bulk-complete"
AUTH = {"Authorization": "Bearer test-token"}


class BulkCompleteTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"TASKBOARD_BULK_TOKEN": "test-token"})
        env.start()
        self.addCleanup(env.stop)
        self.now = fixed_clock()
        self.app = App(clock=lambda: self.now)
        for title in "abc":
            self.app.request("POST", "/tasks", {"title": title})

    def bulk(self, body, headers=AUTH, client="a"):
        return self.app.request("POST", PATH, body, headers=headers, client=client)

    def statuses(self):
        return [t["status"] for t in self.app.request("GET", "/tasks").json()["tasks"]]

    def test_completes_and_returns_tasks(self):
        self.now += timedelta(seconds=5)
        res = self.bulk({"ids": [3, 1]})
        self.assertEqual(res.status, 200, res.text)
        tasks = res.json()["tasks"]
        self.assertEqual([t["id"] for t in tasks], [1, 3])
        self.assertEqual({t["updated_at"] for t in tasks}, {"2027-03-10T09:00:05+00:00"})
        self.assertEqual(self.statuses(), ["done", "todo", "done"])

    def test_unknown_id_changes_nothing(self):
        self.assertEqual(self.bulk({"ids": [1, 99]}).status, 400)
        self.assertEqual(self.statuses(), ["todo"] * 3)

    def test_rejects_bad_input(self):
        bad = [
            {}, {"ids": []}, {"ids": 1}, {"ids": "1"}, {"ids": ["1"]}, {"ids": [True]},
            {"ids": [1.0]}, {"ids": [0]}, {"ids": [-1]}, {"ids": [1, 1]},
            {"ids": list(range(1, 102))}, {"ids": [1], "x": 1},
            b"not json", b"[1]", b"[" * 9000, b" " * 10_001,
        ]
        for i, body in enumerate(bad):
            with self.subTest(body=str(body)[:40]):
                self.assertEqual(self.bulk(body, client=str(i)).status, 400)
        self.assertEqual(self.statuses(), ["todo"] * 3)

    def test_accepts_one_hundred_ids(self):
        for _ in range(97):
            self.app.request("POST", "/tasks", {"title": "x"})
        self.assertEqual(self.bulk({"ids": list(range(1, 101))}).status, 200)

    def test_denies_without_the_token(self):
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "test-token"},
                        {"Authorization": "Bearer é"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.bulk({"ids": [1]}, headers=headers).status, 401)
        self.assertEqual(self.statuses(), ["todo"] * 3)

    def test_denies_when_token_unset_or_empty(self):
        for value in (None, ""):
            with mock.patch.dict(os.environ, {"TASKBOARD_BULK_TOKEN": value or ""}):
                if value is None:
                    del os.environ["TASKBOARD_BULK_TOKEN"]
                for headers in (AUTH, {"Authorization": "Bearer "}):
                    self.assertEqual(self.bulk({"ids": [1]}, headers=headers).status, 401)
        self.assertEqual(self.statuses(), ["todo"] * 3)

    def test_rate_limit(self):
        for _ in range(30):
            self.assertEqual(self.bulk({"ids": [1]}, headers={}).status, 401)
        self.assertEqual(self.bulk({"ids": [1]}).status, 429)
        self.assertEqual(self.bulk({"ids": [1]}, client="b").status, 200)
        self.now += timedelta(seconds=60)
        self.assertEqual(self.bulk({"ids": [1]}).status, 200)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "get", side_effect=RuntimeError("secret")):
            with self.assertLogs(level="ERROR"):
                res = self.bulk({"ids": [1]})
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_over_http(self):
        handler = make_handler(self.app)
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        request = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}{PATH}",
            data=json.dumps({"ids": [2]}).encode(), headers=AUTH, method="POST",
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=5) as res:
            self.assertEqual(res.status, 200)
        self.assertEqual(self.statuses(), ["todo", "done", "todo"])
