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

AUTH = {"X-Import-Token": "test-token"}


@mock.patch.dict(os.environ, {"TASKBOARD_IMPORT_TOKEN": "test-token"})
class ImportTest(unittest.TestCase):
    def setUp(self):
        self.now = fixed_clock()
        self.app = App(clock=lambda: self.now)

    def post(self, body, headers=AUTH):
        return self.app.request("POST", "/tasks/import", body, headers)

    def count(self):
        return len(self.app.store.all())

    def test_imports_valid_and_skips_invalid(self):
        res = self.post({"tasks": [{"title": " a "}, {"title": ""}, {}, 7, None,
                                   {"title": "x", "colour": "red"}, {"title": "b", "status": "done"}]})
        self.assertEqual((res.status, res.json()), (200, {"imported": 2}))
        self.assertEqual([t["title"] for t in self.app.store.all()], ["a", "b"])

    def test_token_required(self):
        body = {"tasks": [{"title": "a"}]}
        for headers in (None, {}, {"X-Import-Token": "wrong"}, {"X-Import-Token": "é"}):
            self.assertEqual(self.post(body, headers).status, 403)
        for configured in ("", None):
            with mock.patch.dict(os.environ):
                os.environ.pop("TASKBOARD_IMPORT_TOKEN")
                if configured is not None:
                    os.environ["TASKBOARD_IMPORT_TOKEN"] = configured
                self.assertEqual(self.post(body, {"X-Import-Token": ""}).status, 403)
        self.assertEqual(self.count(), 0)

    def test_size_limits(self):
        self.assertEqual(self.post({"tasks": [{"title": "a"}] * 501}).status, 400)
        self.assertEqual(self.post(b" " * 2_000_001).status, 400)
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.post({"tasks": [{"title": "a"}] * 500}).json(), {"imported": 500})

    def test_bad_body(self):
        for body in (None, b"no", [], {}, {"tasks": {}}, {"tasks": [], "x": 1}):
            self.assertEqual(self.post(body).status, 400, body)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "add", side_effect=RuntimeError("secret")), self.assertLogs():
            res = self.post({"tasks": [{"title": "a"}]})
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_rate_limit(self):
        for _ in range(10):
            self.assertEqual(self.post({"tasks": []}, {}).status, 403)
        self.assertEqual(self.post({"tasks": []}).status, 429)
        self.now += timedelta(minutes=1)
        self.assertEqual(self.post({"tasks": []}).status, 200)

    def test_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        req = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}/tasks/import",
            json.dumps({"tasks": [{"title": "a"}]}).encode(), AUTH)
        with mock.patch("http.server.BaseHTTPRequestHandler.log_message"):
            with urllib.request.urlopen(req, timeout=5) as res:
                self.assertEqual(json.load(res), {"imported": 1})


if __name__ == "__main__":
    unittest.main()
