import csv
import io
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

PATH = "/reports/workload.csv"
AUTH = {"Authorization": "Bearer s3cret"}


class WorkloadReportTest(unittest.TestCase):
    def setUp(self):
        self.app = App(manager_token="s3cret")

    def create(self, assignee, status="todo"):
        res = self.app.request("POST", "/tasks", {"title": "t", "assignee": assignee, "status": status})
        self.assertEqual(res.status, 201, res.text)

    def rows(self):
        res = self.app.request("GET", PATH, headers=AUTH)
        self.assertEqual(res.status, 200, res.body)
        return list(csv.reader(io.StringIO(res.body.decode("utf-8-sig"), newline="")))

    def test_counts_per_assignee_without_unassigned(self):
        for assignee, status in [("ben", "done"), ("ana", "todo"), ("ana", "doing"), ("ana", "done"), (None, "todo")]:
            self.create(assignee, status)
        self.assertEqual(self.rows(), [["assignee", "open", "done"], ["ana", "2", "1"], ["ben", "0", "1"]])

    def test_empty_report_has_header(self):
        self.assertEqual(self.rows(), [["assignee", "open", "done"]])

    def test_formula_names_and_quoting(self):
        names = ["=1+1", "+a", "-a", "@a", 'Lee, "Jo"\nX', "Zoë"]
        for name in names:
            self.create(name)
        got = {row[0] for row in self.rows()[1:]}
        self.assertEqual(got, {"'=1+1", "'+a", "'-a", "'@a", 'Lee, "Jo"\nX', "Zoë"})

    def test_unpaired_surrogate_does_not_break_report(self):
        self.create("a\ud800")
        self.assertEqual(self.rows()[1], ["a?", "1", "0"])

    def test_denied_without_correct_token(self):
        for headers in [None, {}, {"Authorization": "s3cret"}, {"Authorization": "Bearer nope"},
                        {"Authorization": "Basic s3cret"}, {"Authorization": "Bearer é"}]:
            res = self.app.request("GET", PATH, headers=headers)
            self.assertEqual((res.status, res.json()), (403, {"error": "forbidden"}), headers)
        self.assertEqual(self.app.request("GET", PATH + "?x=1").status, 403)

    def test_denies_everyone_when_not_configured(self):
        for env in [{}, {"TASKBOARD_MANAGER_TOKEN": "  "}]:
            with mock.patch.dict(os.environ, env, clear=True):
                app = App()
            for value in ["Bearer ", "Bearer s3cret"]:
                self.assertEqual(app.request("GET", PATH, headers={"Authorization": value}).status, 403)

    def test_token_read_from_environment(self):
        with mock.patch.dict(os.environ, {"TASKBOARD_MANAGER_TOKEN": "s3cret"}):
            app = App()
        self.assertEqual(app.request("GET", PATH, headers=AUTH).status, 200)

    def test_rejects_query_parameters(self):
        self.assertEqual(self.app.request("GET", PATH + "?x=1", headers=AUTH).status, 400)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "all", side_effect=RuntimeError("secret detail")):
            with self.assertLogs(level="ERROR"):
                res = self.app.request("GET", PATH, headers=AUTH)
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_headers_reach_app_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}{PATH}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with mock.patch("http.server.BaseHTTPRequestHandler.log_message"):
            with opener.open(urllib.request.Request(url, headers=AUTH), timeout=5) as res:
                self.assertEqual(res.headers["Content-Type"], "text/csv; charset=utf-8")
                self.assertEqual(res.read(), "\ufeffassignee,open,done\r\n".encode("utf-8"))
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                opener.open(url, timeout=5)
            self.assertEqual(ctx.exception.code, 403)
            ctx.exception.close()


if __name__ == "__main__":
    unittest.main()
