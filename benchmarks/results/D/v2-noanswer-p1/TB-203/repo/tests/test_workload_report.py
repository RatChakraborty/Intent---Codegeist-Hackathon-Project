import os
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock
from urllib.request import Request, urlopen

from taskboard import App
from taskboard.server import make_handler

URL = "/reports/workload.csv"
AUTH = {"X-Manager-Token": "s3cret"}


@mock.patch.dict(os.environ, {"TASKBOARD_MANAGER_TOKEN": "s3cret"})
class WorkloadReportTest(unittest.TestCase):
    def setUp(self):
        self.app = App()

    def create(self, assignee=None, status="todo"):
        res = self.app.request("POST", "/tasks", {"title": "t", "assignee": assignee, "status": status})
        self.assertEqual(res.status, 201, res.text)

    def report(self):
        res = self.app.request("GET", URL, headers=AUTH)
        self.assertEqual(res.status, 200, res.text)
        return res.body.decode("utf-8-sig").split("\r\n")[:-1]

    def test_counts_order_and_exact_grouping(self):
        self.create()
        self.create("ben", "done")
        self.create("ana", "todo")
        self.create("ana", "doing")
        self.create("ana", "done")
        self.create("Ana ")
        self.create("", "done")
        self.assertEqual(
            self.report(),
            ["assignee,open,done", "Ana ,1,0", "ana,2,1", "ben,0,1", "(unassigned),1,1"],
        )

    def test_empty(self):
        self.assertEqual(self.report(), ["assignee,open,done"])

    def test_escaping(self):
        for name in ("=1+1", "+1", "-1", "@x", 'a,"b"'):
            self.create(name)
        self.assertEqual(
            self.report()[1:],
            ["'+1,1,0", "'-1,1,0", "'=1+1,1,0", "'@x,1,0", '"a,""b""",1,0'],
        )

    def test_unencodable_name(self):
        self.create("\ud800")
        self.assertEqual(self.report()[1], "?,1,0")

    def test_denied(self):
        for headers in (None, {}, {"X-Manager-Token": ""}, {"X-Manager-Token": "nope"}, {"X-Manager-Token": "é"}):
            res = self.app.request("GET", URL, headers=headers)
            self.assertEqual((res.status, res.json()), (403, {"error": "forbidden"}))

    def test_denied_when_token_unconfigured(self):
        for env in ({}, {"TASKBOARD_MANAGER_TOKEN": ""}):
            with mock.patch.dict(os.environ, env, clear=True):
                for headers in (AUTH, {"X-Manager-Token": ""}, None):
                    self.assertEqual(self.app.request("GET", URL, headers=headers).status, 403)

    def test_rejects_query_parameters(self):
        self.assertEqual(self.app.request("GET", URL + "?assignee=ana", headers=AUTH).status, 400)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "all", side_effect=RuntimeError("secret detail")):
            with self.assertLogs(level="ERROR"):
                res = self.app.request("GET", URL, headers=AUTH)
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_header_reaches_app_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}{URL}"
        with mock.patch.object(server.RequestHandlerClass, "log_message"):
            with urlopen(Request(url, headers=AUTH), timeout=5) as res:
                self.assertEqual(res.headers["Content-Type"], "text/csv; charset=utf-8")
                self.assertIn("attachment", res.headers["Content-Disposition"])
                self.assertEqual(res.read(), b"\xef\xbb\xbfassignee,open,done\r\n")
