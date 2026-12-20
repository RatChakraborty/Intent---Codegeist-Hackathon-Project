import csv
import io
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer

from taskboard import App
from taskboard.server import make_handler

AUTH = {"X-Export-Token": "test-token"}


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now, export_token="test-token")

    def export(self, headers=AUTH, path="/tasks/export.csv"):
        return self.app.request("GET", path, headers=headers)

    def rows(self):
        res = self.export()
        self.assertEqual(res.status, 200, res.text)
        return list(csv.reader(io.StringIO(res.text, newline="")))

    def test_header_and_columns(self):
        self.app.request("POST", "/tasks", {"title": 'a, "b"', "description": "secret"})
        stamp = "2027-03-10T09:00:00+00:00"
        self.assertEqual(self.rows(), [
            ["id", "title", "status", "assignee", "due", "created_at", "updated_at"],
            ["1", 'a, "b"', "todo", "", "", stamp, stamp],
        ])
        self.assertTrue(self.export().headers["Content-Type"].startswith("text/csv"))

    def test_formula_cells_are_prefixed(self):
        for value in ("=1", "+1", "-1", "@a", "\t=1", "\r=1"):
            self.app.request("POST", "/tasks", {"title": "t", "assignee": value, "due": value})
        self.app.request("POST", "/tasks", {"title": "=HYPERLINK(1)"})
        rows = self.rows()[1:]
        for row, value in zip(rows, ("=1", "+1", "-1", "@a", "\t=1", "\r=1")):
            self.assertEqual(row[3:5], ["'" + value] * 2)
        self.assertEqual(rows[-1][1], "'=HYPERLINK(1)")

    def test_lone_surrogate_does_not_break_export(self):
        self.app.request("POST", "/tasks", b'{"title": "\\ud800"}')
        self.assertEqual(self.export().status, 200)

    def test_denies_missing_or_wrong_token(self):
        for headers in (None, {}, {"X-Export-Token": "nope"}, {"X-Export-Token": "\u00e9"}):
            self.assertEqual(self.export(headers).status, 401)

    def test_denies_when_token_unset(self):
        self.app = App(export_token="")
        for headers in ({}, {"X-Export-Token": ""}, AUTH):
            self.assertEqual(self.export(headers).status, 401)

    def test_rejects_query_parameters(self):
        self.assertEqual(self.export(path="/tasks/export.csv?status=todo").status, 400)

    def test_export_rate_limit(self):
        for _ in range(10):
            self.assertEqual(self.export().status, 200)
        self.assertEqual(self.export().status, 429)
        self.now += timedelta(seconds=60)
        self.assertEqual(self.export().status, 200)

    def test_failed_auth_rate_limit(self):
        for _ in range(5):
            self.assertEqual(self.export({}).status, 401)
        self.assertEqual(self.export().status, 429)
        self.now += timedelta(seconds=60)
        self.assertEqual(self.export().status, 200)

    def test_unexpected_error_is_generic(self):
        self.app.store.all = lambda: 1 / 0
        with self.assertLogs(level="ERROR"):
            res = self.export()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_server_passes_headers(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/tasks/export.csv"
        request = urllib.request.Request(url, headers={"x-export-token": "test-token"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=5) as res:
            self.assertEqual(res.status, 200)


if __name__ == "__main__":
    unittest.main()
