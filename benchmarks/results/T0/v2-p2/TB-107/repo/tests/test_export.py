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

URL = "/tasks/export.csv"
AUTH = {"Authorization": "Bearer s3cret"}


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now)
        patcher = mock.patch.dict(os.environ, {"TASKBOARD_EXPORT_TOKEN": "s3cret"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def export(self, headers=AUTH, path=URL):
        return self.app.request("GET", path, headers=headers)

    def rows(self):
        res = self.export()
        self.assertEqual(res.status, 200, res.text)
        return list(csv.reader(io.StringIO(res.text, newline="")))

    def test_header_and_columns(self):
        self.assertEqual(self.rows(), [["id", "title", "status", "assignee", "due"]])
        self.app.request("POST", "/tasks", {"title": 'a, "b"\nc', "description": "hidden"})
        self.assertEqual(self.rows()[1], ["1", 'a, "b"\nc', "todo", "", ""])
        self.assertTrue(self.export().headers["Content-Type"].startswith("text/csv"))

    def test_formula_cells_are_prefixed(self):
        for start in ("=", "+", "-", "@", "\t", "\r"):
            value = start + "x"
            self.app.request("POST", "/tasks", {"title": "t", "assignee": value, "due": value})
        self.app.request("POST", "/tasks", {"title": "=1+1"})
        rows = self.rows()[1:]
        for row, start in zip(rows, ("=", "+", "-", "@", "\t", "\r")):
            self.assertEqual(row[3:], ["'" + start + "x"] * 2)
        self.assertEqual(rows[-1][1], "'=1+1")

    def test_refuses_missing_or_wrong_token(self):
        for headers in (None, {}, {"Authorization": "s3cret"}, {"Authorization": "Basic s3cret"},
                        {"Authorization": "Bearer nope"}, {"Authorization": "Bearer \u00e9"}):
            res = self.export(headers)
            self.assertEqual(res.status, 401, headers)
            self.assertEqual(res.json(), {"error": "unauthorized"})

    def test_refuses_when_token_unset_or_empty(self):
        for value in ("", None):
            with mock.patch.dict(os.environ):
                os.environ.pop("TASKBOARD_EXPORT_TOKEN")
                if value is not None:
                    os.environ["TASKBOARD_EXPORT_TOKEN"] = value
                for header in ("Bearer ", "Bearer s3cret"):
                    self.assertEqual(self.export({"Authorization": header}).status, 401)

    def test_rejects_query_parameters(self):
        self.assertEqual(self.export(path=URL + "?status=todo").status, 400)

    def test_rate_limit_counts_failures_and_expires(self):
        for _ in range(10):
            self.assertEqual(self.export({}).status, 401)
        self.assertEqual(self.export().status, 429)
        self.now += timedelta(seconds=60)
        self.assertEqual(self.export().status, 200)

    def test_lone_surrogate_does_not_break_export(self):
        self.app.request("POST", "/tasks", b'{"title": "a\\ud800"}')
        self.assertEqual(self.rows()[1][1], "a?")

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "all", side_effect=RuntimeError("secret detail")):
            with self.assertLogs(level="ERROR"):
                res = self.export()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_server_passes_authorization_header(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        server.RequestHandlerClass.log_message = lambda *args: None
        url = f"http://127.0.0.1:{server.server_port}{URL}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(urllib.request.Request(url, headers=AUTH), timeout=5) as res:
            self.assertEqual(res.status, 200)
            self.assertEqual(res.read(), b"id,title,status,assignee,due\r\n")


if __name__ == "__main__":
    unittest.main()
