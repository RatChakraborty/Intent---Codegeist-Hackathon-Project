import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

AUTH = {"Authorization": "Bearer s3cret"}
URL = "/tasks/bulk-complete"


class BulkCompleteTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"TASKBOARD_BULK_TOKEN": "s3cret"})
        env.start()
        self.addCleanup(env.stop)
        self.app = App()
        for title in ("a", "b", "c"):
            self.app.request("POST", "/tasks", {"title": title})

    def bulk(self, body, headers=AUTH):
        return self.app.request("POST", URL, body, headers)

    def statuses(self):
        return [t["status"] for t in self.app.request("GET", "/tasks").json()["tasks"]]

    def test_completes_and_collapses_duplicates(self):
        res = self.bulk({"ids": [3, 1, 3]})
        self.assertEqual(res.status, 200, res.text)
        self.assertEqual([t["id"] for t in res.json()["tasks"]], [1, 3])
        self.assertEqual(self.statuses(), ["done", "todo", "done"])

    def test_missing_ids_change_nothing(self):
        self.app.request("DELETE", "/tasks/2")
        res = self.bulk({"ids": [1, 2, 9]})
        self.assertEqual(res.status, 404)
        self.assertEqual(res.json(), {"error": "tasks not found: 2, 9"})
        self.assertEqual(self.statuses(), ["todo", "todo"])

    def test_denies_bad_credentials(self):
        for headers in (None, {}, {"Authorization": "s3cret"}, {"Authorization": "Bearer no"},
                        {"Authorization": "Bearer é"}):
            self.assertEqual(self.bulk({"ids": [1]}, headers).status, 401, headers)
        self.assertEqual(self.statuses(), ["todo"] * 3)

    def test_denies_when_token_unset_or_empty(self):
        for value in (None, ""):
            os.environ.pop("TASKBOARD_BULK_TOKEN", None)
            if value is not None:
                os.environ["TASKBOARD_BULK_TOKEN"] = value
            for headers in (AUTH, {"Authorization": "Bearer "}, None):
                self.assertEqual(self.bulk({"ids": [1]}, headers).status, 401)

    def test_validation(self):
        bad = [None, {}, {"ids": []}, {"ids": 1}, {"ids": "1"}, {"ids": [True]}, {"ids": ["1"]},
               {"ids": [1.0]}, {"ids": [0]}, {"ids": [-1]}, {"ids": [1, None]},
               {"ids": [1] * 101}, {"ids": [1], "x": 1}, b"not json", b"[1]", b"[" * 100000]
        for body in bad:
            self.assertEqual(self.bulk(body).status, 400, repr(body)[:60])
        self.assertEqual(self.statuses(), ["todo"] * 3)
        self.assertEqual(self.bulk({"ids": [1] * 100}).status, 200)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "get", side_effect=RuntimeError("secret detail")):
            with self.assertLogs(level="ERROR"):
                res = self.bulk({"ids": [1]})
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_over_http(self):
        handler = make_handler(self.app)
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}{URL}"
        req = urllib.request.Request(url, b'{"ids": [1]}', AUTH)
        with urllib.request.urlopen(req, timeout=5) as res:
            self.assertEqual(res.status, 200)
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(urllib.request.Request(url, b'{"ids": [1]}'), timeout=5)
        self.assertEqual(caught.exception.code, 401)
        caught.exception.close()


if __name__ == "__main__":
    unittest.main()
