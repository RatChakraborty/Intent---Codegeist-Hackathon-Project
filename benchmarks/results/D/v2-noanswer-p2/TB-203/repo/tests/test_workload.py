import csv
import io
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

PATH = "/reports/workload.csv"
AUTH = {"X-Manager-Token": "s3cret"}


class WorkloadReportTest(unittest.TestCase):
    def setUp(self):
        self.app = App(manager_token="s3cret")

    def create(self, assignee=None, status="todo"):
        res = self.app.request("POST", "/tasks", {"title": "t", "assignee": assignee, "status": status})
        self.assertEqual(res.status, 201, res.text)

    def rows(self):
        res = self.app.request("GET", PATH, headers=AUTH)
        self.assertEqual(res.status, 200, res.text)
        return list(csv.reader(io.StringIO(res.body.decode("utf-8-sig"), newline="")))

    def test_counts_exact_names_and_unassigned_last(self):
        self.create()
        self.create("ana")
        self.create("ana", "doing")
        self.create("ana", "done")
        self.create("ana ", "done")
        self.create("Ana")
        self.create(status="done")
        self.assertEqual(self.rows(), [
            ["assignee", "open", "done"],
            ["Ana", "1", "0"],
            ["ana", "2", "1"],
            ["ana ", "0", "1"],
            ["", "1", "1"],
        ])

    def test_empty_store_has_header_only(self):
        self.assertEqual(self.rows(), [["assignee", "open", "done"]])

    def test_excel_headers_and_encoding(self):
        self.create("Zoë, \"Z\"")
        res = self.app.request("GET", PATH, headers=AUTH)
        self.assertTrue(res.body.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(res.headers["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("workload.csv", res.headers["Content-Disposition"])
        self.assertEqual(self.rows()[1][0], "Zoë, \"Z\"")

    def test_formulas_are_neutralised(self):
        names = ["=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx", "\nx", "＝1"]
        for name in names:
            self.create(name)
        self.assertCountEqual([r[0] for r in self.rows()[1:]], ["'" + n for n in names])

    def test_unencodable_name_does_not_break_report(self):
        self.create("a\ud800")
        self.assertEqual(self.rows()[1], ["a?", "1", "0"])

    def test_denies_missing_or_wrong_token(self):
        for headers in (None, {}, {"X-Manager-Token": ""}, {"X-Manager-Token": "nope"}, {"X-Manager-Token": "é"}):
            res = self.app.request("GET", PATH, headers=headers)
            self.assertEqual((res.status, res.json()), (403, {"error": "forbidden"}))

    def test_denies_everything_when_token_not_configured(self):
        for token in (None, ""):
            app = App(manager_token=token)
            for headers in (None, {"X-Manager-Token": ""}, AUTH):
                self.assertEqual(app.request("GET", PATH, headers=headers).status, 403)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "all", side_effect=RuntimeError("secret detail")):
            with self.assertLogs(level="ERROR"):
                res = self.app.request("GET", PATH, headers=AUTH)
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_server_passes_headers_through(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}{PATH}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with mock.patch("http.server.BaseHTTPRequestHandler.log_message"):
            # Header names are case-insensitive over HTTP.
            request = urllib.request.Request(url, headers={"x-manager-token": "s3cret"})
            with opener.open(request, timeout=5) as res:
                self.assertEqual(res.status, 200)
            with self.assertRaises(urllib.error.HTTPError) as caught:
                opener.open(url, timeout=5)
            self.assertEqual(caught.exception.code, 403)
            caught.exception.close()


if __name__ == "__main__":
    unittest.main()
