import threading
import unittest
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

    def create(self, **fields):
        fields.setdefault("title", "t")
        self.assertEqual(self.app.request("POST", "/tasks", fields).status, 201)

    def rows(self):
        res = self.app.request("GET", PATH, headers=AUTH)
        self.assertEqual(res.status, 200, res.text)
        return res.body.decode("utf-8-sig").split("\r\n")[:-1]

    def test_counts_per_assignee_without_unassigned(self):
        self.create(assignee="ben", status="done")
        self.create(assignee="ana")
        self.create(assignee="ana", status="doing")
        self.create(assignee="ana", status="done")
        self.create()
        self.assertEqual(self.rows(), ["assignee,open,done", "ana,2,1", "ben,0,1"])

    def test_formula_and_csv_characters_are_encoded(self):
        for name in ("=1+1", "+a", "-a", "@a", 'x,"y"'):
            self.create(assignee=name)
        self.assertEqual(
            self.rows()[1:],
            ["'+a,1,0", "'-a,1,0", "'=1+1,1,0", "'@a,1,0", '"x,""y""",1,0'],
        )

    def test_lone_surrogate_does_not_break_report(self):
        self.create(assignee="\ud800")
        self.assertEqual(self.rows()[1], "?,1,0")

    def test_denied_without_the_right_token(self):
        for headers in (None, {"X-Manager-Token": ""}, {"X-Manager-Token": "wrong"}, {"X-Manager-Token": "é"}):
            res = self.app.request("GET", PATH, headers=headers)
            self.assertEqual((res.status, res.json()), (403, {"error": "forbidden"}))

    def test_denied_when_not_configured(self):
        with mock.patch.dict("os.environ", clear=True):
            app = App()
        for headers in (None, {"X-Manager-Token": ""}, AUTH):
            self.assertEqual(app.request("GET", PATH, headers=headers).status, 403)

    def test_token_read_from_environment(self):
        with mock.patch.dict("os.environ", {"TASKBOARD_MANAGER_TOKEN": "s3cret"}):
            app = App()
        self.assertEqual(app.request("GET", PATH, headers=AUTH).status, 200)

    def test_query_parameters_rejected(self):
        self.assertEqual(self.app.request("GET", PATH + "?x=1", headers=AUTH).status, 400)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "all", side_effect=RuntimeError("secret detail")):
            with self.assertLogs("taskboard.app"):
                res = self.app.request("GET", PATH, headers=AUTH)
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_server_passes_headers(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        server.RequestHandlerClass.log_message = lambda *args: None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}{PATH}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        request = urllib.request.Request(url, headers={"x-manager-token": "s3cret"})
        with opener.open(request, timeout=5) as res:
            self.assertEqual(res.status, 200)


if __name__ == "__main__":
    unittest.main()
