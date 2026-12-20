import json
import os
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

from .test_baseline import fixed_clock

AUTH = {"Authorization": "Bearer s3cret"}


class BulkCompleteTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"TASKBOARD_BULK_TOKEN": "s3cret"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app = App(clock=fixed_clock)
        for title in ("a", "b", "c"):
            self.app.request("POST", "/tasks", {"title": title})

    def bulk(self, body, headers=AUTH):
        return self.app.request("POST", "/tasks/bulk-complete", body, headers=headers)

    def statuses(self):
        return [t["status"] for t in self.app.request("GET", "/tasks").json()["tasks"]]

    def test_completes_listed_tasks_once_each(self):
        res = self.bulk({"ids": [3, 1, 3]})
        self.assertEqual(res.status, 200, res.text)
        self.assertEqual([t["id"] for t in res.json()["tasks"]], [1, 3])
        self.assertEqual(self.statuses(), ["done", "todo", "done"])

    def test_denies_missing_or_wrong_token(self):
        for headers in (None, {}, {"Authorization": "Bearer nope"}, {"Authorization": "s3cret"},
                        {"Authorization": "Bearer \u00e9"}):
            res = self.bulk({"ids": [1]}, headers)
            self.assertEqual((res.status, res.json()), (403, {"error": "forbidden"}), headers)
        self.assertEqual(self.statuses(), ["todo"] * 3)

    def test_denies_all_when_no_token_configured(self):
        for env in ({}, {"TASKBOARD_BULK_TOKEN": ""}):
            with mock.patch.dict(os.environ, env, clear=True):
                for headers in (AUTH, {"Authorization": "Bearer "}):
                    self.assertEqual(self.bulk({"ids": [1]}, headers).status, 403)
        self.assertEqual(self.statuses(), ["todo"] * 3)

    def test_unknown_id_changes_nothing(self):
        self.assertEqual(self.bulk({"ids": [1, 99]}).status, 400)
        self.assertEqual(self.statuses(), ["todo"] * 3)

    def test_rejects_invalid_input(self):
        bodies = [None, b"not json", [1], {}, {"ids": 1}, {"ids": []}, {"ids": ["1"]},
                  {"ids": [True]}, {"ids": [1.0]}, {"ids": [0]}, {"ids": [1], "x": 1}]
        for body in bodies:
            self.assertEqual(self.bulk(body).status, 400, body)
        self.assertEqual(self.statuses(), ["todo"] * 3)

    def test_limit_is_100_ids(self):
        self.assertEqual(self.bulk({"ids": [1] * 100}).status, 200)
        self.assertEqual(self.bulk({"ids": [2] * 101}).status, 400)
        self.assertEqual(self.statuses(), ["done", "todo", "todo"])

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "get", side_effect=RuntimeError("secret")):
            with self.assertLogs(level="ERROR"):
                res = self.bulk({"ids": [1]})
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_token_passes_through_http_server(self):
        handler = make_handler(self.app)
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        req = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}/tasks/bulk-complete",
            data=json.dumps({"ids": [2]}).encode(), headers=AUTH, method="POST")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=5) as res:
            self.assertEqual(res.status, 200)
        self.assertEqual(self.statuses(), ["todo", "done", "todo"])
