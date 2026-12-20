import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer

from taskboard import App
from taskboard.server import make_handler

TOKEN = "test-token"
AUTH = {"Authorization": "Bearer " + TOKEN}


class ResetTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now, admin_token=TOKEN)
        self.app.request("POST", "/tasks", {"title": "a"})
        self.app.request("POST", "/tasks", {"title": "b"})

    def reset(self, headers=AUTH, body=None, path="/admin/reset"):
        return self.app.request("POST", path, body, headers)

    def count(self):
        return len(self.app.request("GET", "/tasks").json()["tasks"])

    def test_clears_board_and_does_not_reuse_ids(self):
        res = self.reset()
        self.assertEqual((res.status, res.body), (204, b""))
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.app.request("POST", "/tasks", {"title": "c"}).json()["id"], 3)
        self.assertEqual(self.reset({"authorization": "bearer " + TOKEN}).status, 204)

    def test_disabled_without_token(self):
        for token in (None, ""):
            app = App(admin_token=token)
            for headers in (None, AUTH, {"Authorization": "Bearer "}):
                res = app.request("POST", "/admin/reset", headers=headers)
                self.assertEqual((res.status, res.json()), (404, {"error": "not found"}))

    def test_rejects_missing_or_wrong_token(self):
        for value in (None, "", TOKEN, "Basic " + TOKEN, "Bearer nope", "Bearer t\u00e9st"):
            self.app.auth_failures.clear()
            headers = None if value is None else {"Authorization": value}
            self.assertEqual(self.reset(headers).status, 401, value)
        self.assertEqual(self.count(), 2)

    def test_rate_limits_failures(self):
        for _ in range(5):
            self.assertEqual(self.reset({}).status, 401)
        self.assertEqual(self.reset().status, 429)
        self.assertEqual(self.count(), 2)
        self.now += timedelta(seconds=60)
        self.assertEqual(self.reset().status, 204)

    def test_rejects_input(self):
        self.assertEqual(self.reset(body=b"nope").status, 400)
        self.assertEqual(self.reset(body={"keep": 1}).status, 400)
        self.assertEqual(self.reset(path="/admin/reset?keep=1").status, 400)
        self.assertEqual(self.count(), 2)

    def test_server_passes_headers(self):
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
        with opener.open(urllib.request.Request(url, method="POST", headers=AUTH), timeout=5) as res:
            self.assertEqual(res.status, 204)
        self.assertEqual(self.count(), 0)


if __name__ == "__main__":
    unittest.main()
