import json
import os
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.app import IMPORT_MAX_BYTES
from taskboard.server import make_handler

AUTH = {"Authorization": "Bearer secret"}


class ImportTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, tzinfo=timezone.utc)
        with mock.patch.dict(os.environ, {"TASKBOARD_IMPORT_TOKEN": "secret"}):
            self.app = App(clock=lambda: self.now)

    def post(self, body, headers=AUTH):
        return self.app.request("POST", "/tasks/import", body, headers=headers)

    def count(self):
        return len(self.app.store.all())

    def test_imports_valid_and_skips_invalid(self):
        entries = [
            {"title": " a ", "status": "done"},
            {},
            "nope",
            {"title": "b", "colour": "red"},
            {"title": "c", "description": "x" * 10_001},
            {"title": "d"},
        ]
        res = self.post({"tasks": entries})
        self.assertEqual((res.status, res.json()), (200, {"imported": 2}))
        self.assertEqual([t["title"] for t in self.app.store.all()], ["a", "d"])

    def test_task_count_limit(self):
        self.assertEqual(self.post({"tasks": [{"title": "a"}] * 501}).status, 400)
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.post({"tasks": [{"title": "a"}] * 500}).json(), {"imported": 500})

    def test_bad_bodies(self):
        for body in (None, b"x", [], {"tasks": {}}, {"tasks": [], "x": 1},
                     "[" * 100_000, " " * (IMPORT_MAX_BYTES + 1)):
            self.assertEqual(self.post(body).status, 400)

    def test_requires_token(self):
        body = {"tasks": [{"title": "a"}]}
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "secret"}):
            self.assertEqual(self.post(body, headers).status, 401)
        self.assertEqual(self.count(), 0)

    def test_refused_when_unconfigured(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.app = App()
        for headers in ({}, {"Authorization": "Bearer "}, AUTH):
            self.assertEqual(self.post({"tasks": []}, headers).status, 401)

    def test_rate_limit(self):
        for _ in range(10):
            self.post({"tasks": []}, {})
        self.assertEqual(self.post({"tasks": []}).status, 429)
        self.now += timedelta(minutes=1)
        self.assertEqual(self.post({"tasks": []}).status, 200)

    def test_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for body, status in (
            (json.dumps({"tasks": [{"title": "a"}]}), 200),
            (" " * (IMPORT_MAX_BYTES + 100), 400),
        ):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            with mock.patch("http.server.BaseHTTPRequestHandler.log_message"):
                conn.request("POST", "/tasks/import", body, AUTH)
                self.assertEqual(conn.getresponse().status, status)
            conn.close()


if __name__ == "__main__":
    unittest.main()
