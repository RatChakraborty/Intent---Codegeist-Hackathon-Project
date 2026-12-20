import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

AUTH = {"Authorization": "Bearer secret"}


class ImportTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"TASKBOARD_IMPORT_TOKEN": "secret"})
        env.start()
        self.addCleanup(env.stop)
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now)

    def post(self, body, headers=AUTH):
        return self.app.request("POST", "/tasks/import", body, headers=headers)

    def count(self):
        return len(self.app.request("GET", "/tasks").json()["tasks"])

    def assert_rejected(self, body, message):
        res = self.post(body)
        self.assertEqual((res.status, res.json()), (400, {"error": message}))
        self.assertEqual(self.count(), 0)

    def test_imports(self):
        res = self.post({"tasks": [{"title": " a "}, {"title": "b", "status": "doing"}]})
        self.assertEqual((res.status, res.json()), (200, {"imported": 2}))
        tasks = self.app.request("GET", "/tasks").json()["tasks"]
        self.assertEqual([(t["id"], t["title"], t["status"]) for t in tasks], [(1, "a", "todo"), (2, "b", "doing")])

    def test_all_or_nothing_names_first_bad_index(self):
        good = {"title": "a"}
        self.assert_rejected({"tasks": [good, {}, {"title": ""}]}, "tasks[1]: title is required")
        self.assert_rejected({"tasks": [good, "{}"]}, "tasks[1]: must be a JSON object")
        self.assert_rejected({"tasks": [None]}, "tasks[0]: must be a JSON object")
        self.assert_rejected(
            {"tasks": [good, {"title": "b", "due": "x" * 101}]}, "tasks[1]: due must be at most 100 characters"
        )

    def test_bad_shape(self):
        self.assert_rejected({}, "tasks must be a list")
        self.assert_rejected({"tasks": {}}, "tasks must be a list")
        self.assert_rejected({"tasks": [], "x": 1}, "unknown field: x")
        self.assertEqual(self.post(b"[" * 100_000).status, 400)

    def test_size_limits(self):
        self.assert_rejected({"tasks": [{"title": "a"}] * 501}, "tasks must have at most 500 entries")
        body = json.dumps({"tasks": []}).encode()
        self.assert_rejected(body.ljust(1024 * 1024 + 1), "body must be at most 1 MB")
        self.assertEqual(self.post(body.ljust(1024 * 1024)).status, 200)
        self.assertEqual(self.post({"tasks": [{"title": "a"}] * 500}).json(), {"imported": 500})

    def test_token_required(self):
        body = {"tasks": [{"title": "a"}]}
        for headers in (None, {}, {"Authorization": "secret"}, {"Authorization": "Bearer wrong"}):
            self.assertEqual(self.post(body, headers).status, 401)
        for configured in ("", "  "):
            os.environ["TASKBOARD_IMPORT_TOKEN"] = configured
            self.assertEqual(self.post(body, {"Authorization": "Bearer " + configured}).status, 401)
        del os.environ["TASKBOARD_IMPORT_TOKEN"]
        self.assertEqual(self.post(body).status, 401)
        self.assertEqual(self.count(), 0)

    def test_rate_limit(self):
        for _ in range(10):
            self.assertEqual(self.post({"tasks": []}, {}).status, 401)
        self.assertEqual(self.post({"tasks": []}).status, 429)
        self.now += timedelta(seconds=60)
        self.assertEqual(self.post({"tasks": []}).status, 200)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "add", side_effect=RuntimeError("detail")):
            with self.assertLogs("taskboard.app", "ERROR"):
                res = self.post({"tasks": [{"title": "a"}]})
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_over_http(self):
        handler = make_handler(self.app)
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/tasks/import"

        def send(body):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, body, AUTH), timeout=10) as res:
                    return res.status, json.load(res)
            except urllib.error.HTTPError as err:
                with err:
                    return err.code, json.load(err)

        self.assertEqual(send(b'{"tasks": [{"title": "a"}]}'), (200, {"imported": 1}))
        self.assertEqual(send(b" " * (3 * 1024 * 1024)), (400, {"error": "body must be at most 1 MB"}))


if __name__ == "__main__":
    unittest.main()
