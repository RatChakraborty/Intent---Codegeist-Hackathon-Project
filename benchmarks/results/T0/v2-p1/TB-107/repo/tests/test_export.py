import csv
import io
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

PATH = "/tasks/export.csv"
AUTH = {"Authorization": "Bearer s3cret"}


def rows(res):
    return list(csv.reader(io.StringIO(res.text, newline="")))


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.now = fixed_clock()
        self.app = App(clock=lambda: self.now, export_token="s3cret")

    def export(self, headers=AUTH, path=PATH, **kwargs):
        return self.app.request("GET", path, headers=headers, **kwargs)

    def create(self, **fields):
        fields.setdefault("title", "a")
        self.assertEqual(self.app.request("POST", "/tasks", fields).status, 201)

    def test_header_only_when_empty(self):
        res = self.export()
        self.assertEqual(res.status, 200)
        self.assertEqual(res.headers["Content-Type"], "text/csv; charset=utf-8")
        self.assertEqual(res.text, "id,title,status,assignee,due\r\n")

    def test_rows_and_quoting(self):
        self.create(title='Say "hi", then\nleave', description="private", assignee="ana", due="2027-04-01")
        self.create(title="b")
        self.assertEqual(rows(self.export())[1:], [
            ["1", 'Say "hi", then\nleave', "todo", "ana", "2027-04-01"],
            ["2", "b", "todo", "", ""],
        ])

    def test_formulas_are_neutralized(self):
        for value in ("=1+1", "+1", "-1", "@x", "\tx", "\rx"):
            self.create(assignee=value, due=value)
        for row, value in zip(rows(self.export())[1:], ("=1+1", "+1", "-1", "@x", "\tx", "\rx")):
            self.assertEqual(row[3:], ["'" + value, "'" + value])
        self.create(title="  =SUM(A1)")
        self.assertEqual(rows(self.export())[-1][1], "'=SUM(A1)")

    def test_odd_characters_do_not_break_export(self):
        self.create(title="x\ud800y", assignee="a\x00b")
        self.assertEqual(self.export().status, 200)

    def test_refuses_bad_credentials(self):
        for headers in (None, {}, {"Authorization": "s3cret"}, {"Authorization": "Bearer nope"},
                        {"Authorization": "Basic s3cret"}, {"Authorization": "Bearer é"}):
            res = self.export(headers)
            self.assertEqual((res.status, res.json()), (401, {"error": "unauthorized"}), headers)

    def test_unset_token_refuses_everything(self):
        with mock.patch.dict(os.environ, clear=True):
            self.app = App()
        for value in ("Bearer ", "Bearer s3cret"):
            self.assertEqual(self.export({"Authorization": value}).status, 401)

    def test_token_from_environment(self):
        with mock.patch.dict(os.environ, {"TASKBOARD_EXPORT_TOKEN": "s3cret"}):
            self.app = App()
        self.assertEqual(self.export().status, 200)

    def test_bounds_input(self):
        self.assertEqual(self.export(path=PATH + "?x=1").status, 400)
        self.assertEqual(self.export({"Authorization": "Bearer " + "a" * 2000}).status, 400)

    def test_rate_limit_per_client(self):
        for _ in range(10):
            self.assertEqual(self.export({}, client="a").status, 401)
        self.assertEqual(self.export(client="a").status, 429)
        self.assertEqual(self.export(client="b").status, 200)
        self.now += timedelta(minutes=1)
        self.assertEqual(self.export(client="a").status, 200)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "all", side_effect=RuntimeError("secret detail")):
            with self.assertLogs("taskboard.app", "ERROR"):
                res = self.export()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}{PATH}"
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with mock.patch("sys.stderr", io.StringIO()):
                with opener.open(urllib.request.Request(url, headers=AUTH), timeout=5) as res:
                    self.assertEqual(res.read(), b"id,title,status,assignee,due\r\n")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
