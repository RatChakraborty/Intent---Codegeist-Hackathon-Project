import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from taskboard import App
from taskboard.server import redact

SECRET = "test-team-secret"
AUTH = {"Authorization": "Bearer " + SECRET}


class ShareTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now, share_secret=SECRET)
        self.task = self.app.request("POST", "/tasks", {"title": "Client task"}).json()

    def share(self, headers=AUTH, task_id=1, body=None):
        return self.app.request("POST", f"/tasks/{task_id}/share", body, headers=headers)

    def token(self):
        res = self.share()
        self.assertEqual(res.status, 201, res.text)
        return res.json()["token"]

    def view(self, token):
        return self.app.request("GET", f"/shared/{token}")

    def test_share_and_view(self):
        res = self.view(self.token())
        self.assertEqual(res.status, 200)
        self.assertEqual(res.json(), self.task)

    def test_shared_link_is_read_only(self):
        token = self.token()
        for method in ("POST", "PATCH", "DELETE"):
            self.assertEqual(self.app.request(method, f"/shared/{token}", {}).status, 404)

    def test_requires_secret(self):
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": SECRET},
                        {"Authorization": "Bearer \u00e9"}):
            self.assertEqual(self.share(headers=headers).status, 401)
            self.assertEqual(self.app.request("DELETE", "/tasks/1/share", headers=headers).status, 401)
        self.assertEqual(self.share(headers={"authorization": "bearer " + SECRET}).status, 201)

    def test_unset_secret_rejects_everything(self):
        for secret in (None, "", "  "):
            app = App(share_secret=secret)
            app.request("POST", "/tasks", {"title": "a"})
            for headers in (None, {"Authorization": "Bearer "}, AUTH):
                self.assertEqual(app.request("POST", "/tasks/1/share", headers=headers).status, 401)

    def test_bad_input(self):
        self.assertEqual(self.share(task_id=99).status, 404)
        self.assertEqual(self.share(task_id="9" * 5000).status, 400)
        self.assertEqual(self.share(body={"days": 99}).status, 400)
        self.assertEqual(self.share(body=b"nope").status, 400)
        for token in ("", "short", "a" * 5000):
            self.assertEqual(self.view(token).status, 400)
        self.assertEqual(self.view("a" * 43).status, 404)

    def test_expires_after_seven_days(self):
        token = self.token()
        self.now += timedelta(days=7, seconds=-1)
        self.assertEqual(self.view(token).status, 200)
        self.now += timedelta(seconds=1)
        self.assertEqual(self.view(token).status, 404)

    def test_revoke_invalidates_only_that_tasks_tokens(self):
        first, second = self.token(), self.token()
        self.app.request("POST", "/tasks", {"title": "other"})
        other = self.share(task_id=2).json()["token"]
        self.assertEqual(self.app.request("DELETE", "/tasks/1/share", headers=AUTH).status, 204)
        self.assertEqual(self.view(first).status, 404)
        self.assertEqual(self.view(second).status, 404)
        self.assertEqual(self.view(other).status, 200)

    def test_deleted_task_is_not_visible(self):
        token = self.token()
        self.app.request("DELETE", "/tasks/1")
        self.assertEqual(self.view(token).status, 404)

    def test_rate_limits(self):
        for _ in range(30):
            self.assertEqual(self.share(headers={}).status, 401)
        self.assertEqual(self.share().status, 429)
        for _ in range(60):
            self.view("a" * 43)
        self.assertEqual(self.view("a" * 43).status, 429)
        self.assertEqual(self.app.request("GET", "/shared/" + "a" * 43, client="other").status, 404)
        self.now += timedelta(minutes=1)
        self.assertEqual(self.share().status, 201)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "add_share", side_effect=RuntimeError("detail")):
            with self.assertLogs("taskboard.app", "ERROR") as logs:
                res = self.share()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))
        self.assertNotIn("detail", "".join(logs.output))

    def test_log_redaction(self):
        token = self.token()
        for line in (f"GET /shared/{token} HTTP/1.1", f"GET /x?t={token} HTTP/1.1"):
            self.assertNotIn(token, redact(line))


if __name__ == "__main__":
    unittest.main()
