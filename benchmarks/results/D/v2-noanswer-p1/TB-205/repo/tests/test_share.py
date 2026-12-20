import io
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from taskboard import App
from taskboard.server import make_handler, redact

KEY = "test-key"
AUTH = {"Authorization": f"Bearer {KEY}"}


class ShareTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = self.make_app(KEY)

    def make_app(self, key):
        env = {} if key is None else {"TASKBOARD_API_KEY": key}
        with mock.patch.dict(os.environ, env, clear=True):
            app = App(clock=lambda: self.now)
        app.request("POST", "/tasks", {"title": "Report", "assignee": "ana", "due": "Friday"})
        return app

    def share(self, headers=AUTH, path="/tasks/1/share", body=None):
        return self.app.request("POST", path, body, headers)

    def test_share_and_read_only_allowed_fields(self):
        res = self.share()
        self.assertEqual(res.status, 201)
        self.assertEqual(list(res.json()), ["token"])
        shared = self.app.request("GET", f"/shared/{res.json()['token']}")
        self.assertEqual(shared.status, 200)
        self.assertEqual(
            shared.json(),
            {"title": "Report", "description": "", "status": "todo", "due": "Friday"},
        )

    def test_shared_link_is_read_only(self):
        token = self.share().json()["token"]
        for method in ("POST", "PATCH", "DELETE"):
            self.assertEqual(self.app.request(method, f"/shared/{token}", {}).status, 404)

    def test_bad_or_missing_key_is_rejected(self):
        for headers in (None, {}, {"Authorization": KEY}, {"Authorization": "Bearer nope"},
                        {"Authorization": "Bearer "}, {"Authorization": "Bearer k\u00e9y"}):
            self.assertEqual(self.share(headers).status, 401, headers)
        # No hint about which tasks exist.
        self.assertEqual(self.share({}, "/tasks/99/share").status, 401)

    def test_no_configured_key_rejects_everything(self):
        for key in (None, "", "  "):
            self.app = self.make_app(key)
            for headers in (None, AUTH, {"Authorization": "Bearer "}):
                self.assertEqual(self.share(headers).status, 401)

    def test_expires_after_seven_days(self):
        token = self.share().json()["token"]
        self.now += timedelta(days=7, seconds=-1)
        self.assertEqual(self.app.request("GET", f"/shared/{token}").status, 200)
        self.now += timedelta(seconds=1)
        self.assertEqual(self.app.request("GET", f"/shared/{token}").status, 404)

    def test_unknown_token_and_deleted_task(self):
        self.assertEqual(self.app.request("GET", "/shared/" + "a" * 43).status, 404)
        token = self.share().json()["token"]
        self.app.request("DELETE", "/tasks/1")
        self.assertEqual(self.app.request("GET", f"/shared/{token}").status, 404)

    def test_input_validation(self):
        self.assertEqual(self.share(path="/tasks/99/share").status, 404)
        self.assertEqual(self.share(path="/tasks/abc/share").status, 400)
        self.assertEqual(self.share(path=f"/tasks/{'9' * 5000}/share").status, 400)
        self.assertEqual(self.share(body={"days": 30}).status, 400)
        self.assertEqual(self.share(body=b"nope").status, 400)
        self.assertEqual(self.app.request("GET", "/shared/short").status, 400)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "add_share", side_effect=RuntimeError("secret")):
            res = self.share()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_token_is_redacted_from_logs(self):
        self.assertEqual(redact('"GET /shared/abc-_1 HTTP/1.1"'), '"GET /shared/[redacted] HTTP/1.1"')
        handler = make_handler(self.app).__new__(make_handler(self.app))
        handler.client_address = ("127.0.0.1", 1)
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            handler.log_message('"%s" %s %s', "GET /shared/sekrit HTTP/1.1", "200", "-")
        self.assertNotIn("sekrit", err.getvalue())
        self.assertIn("[redacted]", err.getvalue())


if __name__ == "__main__":
    unittest.main()
