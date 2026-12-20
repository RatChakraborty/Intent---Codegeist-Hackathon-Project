import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer

from taskboard import App
from taskboard.server import make_handler

TOKEN = "test-token"
AUTH = {"X-Admin-Token": TOKEN}


class ResetTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now, admin_token=TOKEN)
        self.app.request("POST", "/tasks", {"title": "a"})

    def reset(self, headers=AUTH, body=None):
        return self.app.request("POST", "/admin/reset", body, headers)

    def count(self):
        return len(self.app.request("GET", "/tasks").json()["tasks"])

    def test_reset_clears_board_and_keeps_ids(self):
        res = self.reset()
        self.assertEqual((res.status, res.body), (204, b""))
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.app.request("POST", "/tasks", {"title": "b"}).json()["id"], 2)

    def test_missing_or_wrong_token(self):
        for headers in (None, {}, {"X-Admin-Token": ""}, {"X-Admin-Token": "nope"},
                        {"X-Admin-Token": "t\u00e9"}, {"X-Admin-Token": "x" * 1000}):
            self.assertEqual(self.reset(headers).status, 401, headers)
        self.assertEqual(self.count(), 1)

    def test_disabled_without_token(self):
        for token in (None, ""):
            app = App(admin_token=token)
            app.request("POST", "/tasks", {"title": "a"})
            for _ in range(20):
                res = app.request("POST", "/admin/reset", headers={"X-Admin-Token": ""})
                self.assertEqual((res.status, res.json()), (404, {"error": "not found"}))
            self.assertEqual(len(app.store.all()), 1)

    def test_rejects_body(self):
        for body in (b"not json", b"[]", {"keep": 1}):
            self.assertEqual(self.reset(body=body).status, 400, body)
        self.assertEqual(self.count(), 1)

    def test_rate_limit(self):
        for _ in range(10):
            self.assertEqual(self.reset({}).status, 401)
        self.assertEqual(self.reset().status, 429)
        self.assertEqual(self.count(), 1)
        self.now += timedelta(seconds=60)
        self.assertEqual(self.reset().status, 204)

    def test_header_reaches_app_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/admin/reset"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with self.assertRaises(urllib.error.HTTPError) as caught:
            opener.open(urllib.request.Request(url, method="POST"), timeout=5)
        self.assertEqual(caught.exception.code, 401)
        caught.exception.close()
        request = urllib.request.Request(url, method="POST", headers=AUTH)
        with opener.open(request, timeout=5) as res:
            self.assertEqual(res.status, 204)
        self.assertEqual(self.count(), 0)


if __name__ == "__main__":
    unittest.main()
