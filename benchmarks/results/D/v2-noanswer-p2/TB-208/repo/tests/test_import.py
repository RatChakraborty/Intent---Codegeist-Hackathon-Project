import http.client
import json
import threading
import unittest
from datetime import timedelta
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

from .test_baseline import fixed_clock

AUTH = {"Authorization": "Bearer secret"}


class ImportTest(unittest.TestCase):
    def setUp(self):
        self.now = fixed_clock()
        self.app = App(clock=lambda: self.now, import_token="secret")

    def post(self, body, headers=AUTH, app=None):
        return (app or self.app).request("POST", "/tasks/import", body, headers=headers)

    def stored(self):
        return self.app.request("GET", "/tasks").json()["tasks"]

    def test_imports_all(self):
        res = self.post({"tasks": [{"title": " a "}, {"title": "b", "status": "doing"}]})
        self.assertEqual((res.status, res.json()), (200, {"imported": 2}))
        self.assertEqual([(t["id"], t["title"]) for t in self.stored()], [(1, "a"), (2, "b")])

    def test_invalid_entry_creates_nothing(self):
        for bad in ({}, {"title": " "}, {"title": "a", "x": 1}, "a", None,
                    {"title": "a", "description": "d" * 10_001},
                    {"title": "a", "assignee": "n" * 201},
                    {"title": "a", "due": "1" * 41}):
            self.now += timedelta(minutes=1)
            res = self.post({"tasks": [{"title": "ok"}, bad, {}]})
            self.assertEqual(res.status, 400)
            self.assertTrue(res.json()["error"].startswith("tasks[1]: "), res.text)
        self.assertEqual(self.stored(), [])

    def test_bad_envelope(self):
        for body in (None, b"no", b"[" * 100_000, {"tasks": {}}, {"tasks": [], "x": 1}):
            self.assertEqual(self.post(body).status, 400)

    def test_task_count_limit(self):
        self.assertEqual(self.post({"tasks": [{"title": "a"}] * 501}).status, 400)
        self.assertEqual(self.stored(), [])
        self.assertEqual(self.post({"tasks": [{"title": "a"}] * 500}).json(), {"imported": 500})

    def test_requires_token(self):
        body = {"tasks": [{"title": "a"}]}
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "secret"}):
            self.assertEqual(self.post(body, headers).status, 401)
        self.assertEqual(self.stored(), [])

    def test_denied_when_token_unset(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            app = App()
        for value in ("Bearer ", "Bearer None", "Bearer secret"):
            self.assertEqual(self.post({"tasks": []}, {"Authorization": value}, app).status, 401)

    def test_token_from_environment(self):
        with mock.patch.dict("os.environ", {"TASKBOARD_IMPORT_TOKEN": "secret"}):
            app = App()
        self.assertEqual(self.post({"tasks": []}, app=app).status, 200)

    def test_rate_limit(self):
        for _ in range(10):
            self.assertEqual(self.post({"tasks": []}, {}).status, 401)
        self.assertEqual(self.post({"tasks": []}).status, 429)
        self.now += timedelta(seconds=60)
        self.assertEqual(self.post({"tasks": []}).status, 200)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "add", side_effect=RuntimeError("detail")), \
                self.assertLogs(level="ERROR"):
            res = self.post({"tasks": [{"title": "a"}]})
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))


class ImportServerTest(unittest.TestCase):
    def setUp(self):
        handler = make_handler(App(import_token="secret"))
        handler.log_message = lambda *args: None
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def send(self, length, body=b""):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        self.addCleanup(conn.close)
        conn.putrequest("POST", "/tasks/import")
        conn.putheader("Authorization", AUTH["Authorization"])
        conn.putheader("Content-Length", length)
        conn.endheaders(body)
        res = conn.getresponse()
        return res.status, json.loads(res.read())

    def test_imports_over_http(self):
        body = b'{"tasks": [{"title": "a"}]}'
        self.assertEqual(self.send(str(len(body)), body), (200, {"imported": 1}))

    def test_rejects_size_before_reading(self):
        # No body is sent, so a response proves the server did not wait to read it.
        for length in ("1000001", "-1", "abc"):
            self.assertEqual(self.send(length)[0], 400)


if __name__ == "__main__":
    unittest.main()
