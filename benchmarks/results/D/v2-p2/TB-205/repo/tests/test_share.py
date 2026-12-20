import io
import json
import os
import threading
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler, redact

KEY = "test-team-key"
AUTH = {"Authorization": f"Bearer {KEY}"}


class ShareTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"TASKBOARD_API_KEY": KEY})
        env.start()
        self.addCleanup(env.stop)
        self.now = datetime(2027, 3, 10, 9, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now)
        self.app.request("POST", "/tasks", {"title": "Client task", "assignee": "ana", "due": "2027-04-01"})

    def share(self, headers=AUTH, path="/tasks/1/share", body=None, client="a"):
        return self.app.request("POST", path, body, headers=headers, client=client)

    def read(self, token, client="a"):
        return self.app.request("GET", f"/shared/{token}", client=client)

    def test_share_and_read_only_listed_fields(self):
        res = self.share()
        self.assertEqual(res.status, 201, res.text)
        self.assertEqual(list(res.json()), ["token"])
        shared = self.read(res.json()["token"])
        self.assertEqual(shared.status, 200)
        self.assertEqual(
            shared.json(),
            {"title": "Client task", "description": "", "status": "todo", "due": "2027-04-01"},
        )

    def test_shared_is_read_only(self):
        token = self.share().json()["token"]
        for method in ("POST", "PATCH", "DELETE"):
            self.assertEqual(self.app.request(method, f"/shared/{token}", headers=AUTH).status, 404)

    def test_bad_or_missing_key_is_denied(self):
        for headers in (None, {}, {"Authorization": KEY}, {"Authorization": "Bearer nope"},
                        {"Authorization": "Bearer "}, {"Authorization": "Bearer é"}):
            self.assertEqual(self.share(headers).status, 401, headers)
        self.assertEqual(self.share(None, "/tasks/99/share").status, 401)

    def test_unset_or_empty_key_denies(self):
        for value in (None, ""):
            with mock.patch.dict(os.environ):
                os.environ.pop("TASKBOARD_API_KEY")
                if value is not None:
                    os.environ["TASKBOARD_API_KEY"] = value
                self.assertEqual(self.share().status, 401)
                self.assertEqual(self.share({"Authorization": "Bearer "}).status, 401)

    def test_input_validation(self):
        self.assertEqual(self.share(path="/tasks/99/share").status, 404)
        self.assertEqual(self.share(path=f"/tasks/{'9' * 5000}/share").status, 400)
        self.assertEqual(self.share(body={"days": 30}).status, 400)
        self.assertEqual(self.share(body=b"nope").status, 400)
        for token in ("", "short", "a" * 44, "!" * 43):
            self.assertEqual(self.read(token).status, 400, token)
        self.assertEqual(self.read("a" * 43).status, 404)

    def test_expires_after_seven_days(self):
        token = self.share().json()["token"]
        self.now += timedelta(days=7, seconds=-1)
        self.assertEqual(self.read(token).status, 200)
        self.now += timedelta(seconds=1)
        self.assertEqual(self.read(token).status, 404)

    def test_resharing_replaces_link(self):
        old = self.share().json()["token"]
        new = self.share().json()["token"]
        self.assertEqual(self.read(old).status, 404)
        self.assertEqual(self.read(new).status, 200)

    def test_deleted_task_is_not_shared(self):
        token = self.share().json()["token"]
        self.app.request("DELETE", "/tasks/1")
        self.assertEqual(self.read(token).status, 404)

    def test_rate_limits(self):
        for _ in range(10):
            self.assertEqual(self.share({}).status, 401)
        self.assertEqual(self.share().status, 429)
        self.assertEqual(self.share(client="b").status, 201)
        for _ in range(60):
            self.assertEqual(self.read("a" * 43).status, 404)
        self.assertEqual(self.read("a" * 43).status, 429)
        self.now += timedelta(minutes=1)
        self.assertEqual(self.share().status, 201)
        self.assertEqual(self.read("a" * 43).status, 404)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.shares, "put", side_effect=RuntimeError("secret detail")):
            with self.assertLogs("taskboard.app", "ERROR") as logs:
                res = self.share()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))
        self.assertNotIn("secret detail", "".join(logs.output))

    def test_redact(self):
        self.assertEqual(redact('"GET /shared/abc?x=1 HTTP/1.1" 200'), '"GET /shared/[redacted] HTTP/1.1" 200')
        self.assertNotIn("abc", redact("GET //shared//abc"))

    def test_over_http_without_logging_secrets(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        thread = threading.Thread(target=server.serve_forever)
        log = io.StringIO()
        with redirect_stderr(log):
            thread.start()
            try:
                def call(method, path, headers={}):
                    conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                    conn.request(method, path, headers=headers)
                    res = conn.getresponse()
                    data = res.read()
                    conn.close()
                    return res.status, data

                status, data = call("POST", "/tasks/1/share", AUTH)
                self.assertEqual(status, 201)
                token = json.loads(data)["token"]
                self.assertEqual(call("GET", f"/shared/{token}")[0], 200)
                call("PUT", f"/shared/{token}")
            finally:
                server.shutdown()
                thread.join()
                server.server_close()
        self.assertIn("/shared/[redacted]", log.getvalue())
        self.assertNotIn(token, log.getvalue())
        self.assertNotIn(KEY, log.getvalue())


if __name__ == "__main__":
    unittest.main()
