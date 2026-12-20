import json
import os
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

PATH = "/tasks/bulk-complete"
AUTH = {"Authorization": "Bearer test-token"}


class BulkCompleteTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"TASKBOARD_API_TOKEN": "test-token"})
        env.start()
        self.addCleanup(env.stop)
        self.app = App()
        for title in ("a", "b", "c"):
            self.app.request("POST", "/tasks", {"title": title})

    def bulk(self, body, headers=AUTH):
        return self.app.request("POST", PATH, body, headers=headers)

    def statuses(self):
        return [t["status"] for t in self.app.request("GET", "/tasks").json()["tasks"]]

    def test_completes_listed_tasks(self):
        res = self.bulk({"ids": [3, 1, 3]})
        self.assertEqual(res.status, 200, res.text)
        self.assertEqual([t["id"] for t in res.json()["tasks"]], [1, 3])
        self.assertEqual(self.statuses(), ["done", "todo", "done"])

    def test_missing_ids_change_nothing(self):
        self.app.request("DELETE", "/tasks/2")
        res = self.bulk({"ids": [1, 2, 99]})
        self.assertEqual(res.status, 404)
        self.assertEqual(res.json(), {"error": "tasks not found: 2, 99"})
        self.assertEqual(self.statuses(), ["todo", "todo"])

    def test_denies_bad_credentials(self):
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "test-token"},
                        {"Authorization": "Bearer "}, {"Authorization": "Bearer é"}):
            self.assertEqual(self.bulk({"ids": [1]}, headers).status, 401, headers)
        self.assertEqual(self.statuses(), ["todo"] * 3)

    def test_denies_all_when_token_not_configured(self):
        for value in (None, "", "  "):
            with mock.patch.dict(os.environ):
                os.environ.pop("TASKBOARD_API_TOKEN")
                if value is not None:
                    os.environ["TASKBOARD_API_TOKEN"] = value
                for headers in (AUTH, {"Authorization": "Bearer "}):
                    self.assertEqual(self.bulk({"ids": [1]}, headers).status, 401)

    def test_limit(self):
        self.assertEqual(self.bulk({"ids": [1] * 100}).status, 200)
        self.assertEqual(self.bulk({"ids": [1] * 101}).status, 400)

    def test_invalid_input(self):
        bodies = [None, {}, {"ids": []}, {"ids": 1}, {"ids": "1"}, {"ids": [0]}, {"ids": [-1]},
                  {"ids": [True]}, {"ids": [1.0]}, {"ids": ["1"]}, {"ids": [2**53]},
                  {"ids": [1], "x": 1}, b"not json", b"[1]", b"[" * 9000, b" " * 10001]
        for body in bodies:
            self.assertEqual(self.bulk(body).status, 400, repr(body)[:60])
        self.assertEqual(self.statuses(), ["todo"] * 3)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "get", side_effect=RuntimeError("secret detail")):
            with self.assertLogs("taskboard.app", "ERROR"):
                res = self.bulk({"ids": [1]})
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_token_passes_through_http_server(self):
        handler = make_handler(self.app)
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}{PATH}"
        req = urllib.request.Request(url, json.dumps({"ids": [1]}).encode(), AUTH, method="POST")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=5) as res:
            self.assertEqual(json.load(res)["tasks"][0]["status"], "done")


if __name__ == "__main__":
    unittest.main()
