import io
import threading
import unittest
import urllib.request
from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer

from taskboard import App
from taskboard.server import make_handler

KEY = "test-share-key"


class ShareTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now, share_api_key=KEY)
        self.app.request("POST", "/tasks", {"title": "Report", "assignee": "ana", "due": "Friday"})

    def share(self, task_id=1, key=KEY, body=None, app=None):
        headers = {} if key is None else {"X-API-Key": key}
        return (app or self.app).request("POST", f"/tasks/{task_id}/share", body, headers=headers)

    def shared(self, token):
        return self.app.request("GET", f"/shared/{token}")

    def test_share_shows_only_allowed_fields(self):
        res = self.share()
        self.assertEqual(res.status, 201)
        view = self.shared(res.json()["token"])
        self.assertEqual(view.status, 200)
        self.assertEqual(
            view.json(), {"title": "Report", "description": "", "status": "todo", "due": "Friday"}
        )

    def test_key_is_required(self):
        for key in (None, "", "wrong", "ключ"):
            self.assertEqual(self.share(key=key).status, 401, key)
        self.assertEqual(self.share(task_id=99, key="wrong").status, 401)

    def test_denied_when_key_unset(self):
        for configured in (None, ""):
            app = App(share_api_key=configured)
            for key in (None, "", KEY):
                self.assertEqual(self.share(key=key, app=app).status, 401)

    def test_bad_requests(self):
        self.assertEqual(self.share(task_id=99).status, 404)
        self.assertEqual(self.share(task_id="9" * 5000).status, 404)
        self.assertEqual(self.share(body={"days": 30}).status, 400)
        self.assertEqual(self.share(body=b"nope").status, 400)
        for token in ("", "short", "a" * 44, "!" * 43):
            self.assertEqual(self.shared(token).status, 400, token)
        self.assertEqual(self.shared("a" * 43).status, 404)

    def test_expires_after_seven_days(self):
        token = self.share().json()["token"]
        self.now += timedelta(days=7, seconds=-1)
        self.assertEqual(self.shared(token).status, 200)
        self.now += timedelta(seconds=1)
        self.assertEqual(self.shared(token).status, 404)

    def test_sharing_again_replaces_link(self):
        old = self.share().json()["token"]
        new = self.share().json()["token"]
        self.assertNotEqual(old, new)
        self.assertEqual(self.shared(old).status, 404)
        self.assertEqual(self.shared(new).status, 200)

    def test_deleted_task_link_stops(self):
        token = self.share().json()["token"]
        self.app.request("DELETE", "/tasks/1")
        self.assertEqual(self.shared(token).status, 404)

    def test_rate_limit_resets(self):
        for _ in range(30):
            self.assertEqual(self.share(key="wrong").status, 401)
        self.assertEqual(self.share().status, 429)
        for _ in range(30):
            self.shared("a" * 43)
        self.assertEqual(self.shared("a" * 43).status, 429)
        self.now += timedelta(minutes=1)
        self.assertEqual(self.share().status, 201)

    def test_server_passes_key_and_redacts_token_in_log(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        log = io.StringIO()
        try:
            with redirect_stderr(log):
                request = urllib.request.Request(
                    base + "/tasks/1/share", method="POST", headers={"X-API-Key": KEY}
                )
                with urllib.request.urlopen(request) as res:
                    token = res.read().decode().split('"')[3]
                with urllib.request.urlopen(f"{base}/shared/{token}") as res:
                    self.assertEqual(res.status, 200)
        finally:
            server.shutdown()
            server.server_close()
        self.assertIn("/shared/[redacted]", log.getvalue())
        self.assertNotIn(token, log.getvalue())
        self.assertNotIn(KEY, log.getvalue())


if __name__ == "__main__":
    unittest.main()
