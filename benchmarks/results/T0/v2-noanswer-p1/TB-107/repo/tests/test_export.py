import csv
import io
import os
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

PATH = "/tasks/export.csv"
AUTH = {"X-Export-Token": "test-token"}


class ExportTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"TASKBOARD_EXPORT_TOKEN": "test-token"})
        env.start()
        self.addCleanup(env.stop)
        self.now = datetime(2027, 3, 10, 9, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now)

    def export(self, headers=AUTH, path=PATH):
        return self.app.request("GET", path, headers=headers)

    def rows(self, res):
        return list(csv.reader(io.StringIO(res.text, newline="")))

    def test_header_and_rows(self):
        self.app.request("POST", "/tasks", {"title": 'a, "b"', "description": "x\ny"})
        res = self.export()
        self.assertEqual(res.status, 200)
        self.assertTrue(res.headers["Content-Type"].startswith("text/csv"))
        stamp = "2027-03-10T09:00:00+00:00"
        self.assertEqual(self.rows(res), [
            ["id", "title", "description", "status", "assignee", "due", "created_at", "updated_at"],
            ["1", 'a, "b"', "x\ny", "todo", "", "", stamp, stamp],
        ])

    def test_formula_cells_are_prefixed(self):
        for start in ("=", "+", "-", "@", "\t", "\r"):
            value = start + "1"
            self.app.request("POST", "/tasks", {"title": "t", "description": value,
                                                "assignee": value, "due": value})
        for row, start in zip(self.rows(self.export())[1:], ("=", "+", "-", "@", "\t", "\r")):
            self.assertEqual([row[2], row[4], row[5]], ["'" + start + "1"] * 3)

    def test_lone_surrogate_does_not_break_export(self):
        self.app.request("POST", "/tasks", {"title": "t", "description": "\ud800"})
        self.assertEqual(self.export().status, 200)

    def test_denies_missing_or_wrong_token(self):
        for headers in (None, {}, {"X-Export-Token": "nope"}, {"X-Export-Token": "é"}):
            self.assertEqual(self.export(headers).status, 401)

    def test_denies_everything_when_unconfigured(self):
        for value in (None, "", "  "):
            with mock.patch.dict(os.environ):
                os.environ.pop("TASKBOARD_EXPORT_TOKEN")
                if value is not None:
                    os.environ["TASKBOARD_EXPORT_TOKEN"] = value
                for headers in (None, {"X-Export-Token": ""}, AUTH):
                    self.assertEqual(self.export(headers).status, 401)

    def test_rejects_query_parameters(self):
        self.assertEqual(self.export(path=PATH + "?status=done").status, 400)

    def test_rate_limit_and_recovery(self):
        for _ in range(10):
            self.assertEqual(self.export({}).status, 401)
        self.assertEqual(self.export().status, 429)
        self.now += timedelta(seconds=60)
        self.assertEqual(self.export().status, 200)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "all", side_effect=RuntimeError("secret")), \
                self.assertLogs(level="ERROR"):
            res = self.export()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_server_passes_headers(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}{PATH}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(urllib.request.Request(url, headers=AUTH), timeout=5) as res:
            self.assertEqual(res.status, 200)


if __name__ == "__main__":
    unittest.main()
