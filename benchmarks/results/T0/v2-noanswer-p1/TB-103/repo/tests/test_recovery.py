import os
import unittest
from unittest import mock

from taskboard import App

from .test_baseline import fixed_clock

AUTH = {"Authorization": "Bearer test-token"}


def make_app(token="test-token"):
    env = {} if token is None else {"TASKBOARD_TOKEN": token}
    with mock.patch.dict(os.environ, env, clear=True):
        return App(clock=fixed_clock)


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        self.task = self.app.request("POST", "/tasks", {"title": "a", "assignee": "ana"}).json()

    def call(self, method, path, body=None, headers=AUTH):
        return self.app.request(method, path, body, headers=headers)

    def test_delete_list_restore(self):
        self.assertEqual(self.call("DELETE", "/tasks/1").status, 204)
        self.assertEqual(self.call("GET", "/tasks").json(), {"tasks": []})
        self.assertEqual(self.call("GET", "/tasks?deleted=false").json(), {"tasks": []})
        self.assertEqual(self.call("PATCH", "/tasks/1", {"title": "b"}).status, 404)
        deleted = self.call("GET", "/tasks?deleted=true").json()["tasks"]
        self.assertEqual(deleted, [{**self.task, "deleted_at": "2027-03-10T09:00:00+00:00"}])
        res = self.call("POST", "/tasks/1/restore")
        self.assertEqual((res.status, res.json()), (200, self.task))
        self.assertEqual(self.call("GET", "/tasks").json(), {"tasks": [self.task]})
        self.assertEqual(self.call("GET", "/tasks?deleted=true").json(), {"tasks": []})

    def test_restore_of_live_or_unknown_task_is_404(self):
        self.assertEqual(self.call("POST", "/tasks/1/restore").status, 404)
        self.assertEqual(self.call("POST", "/tasks/99/restore").status, 404)

    def test_filters_apply_to_deleted_list(self):
        self.call("DELETE", "/tasks/1")
        self.assertEqual(len(self.call("GET", "/tasks?deleted=true&assignee=ana").json()["tasks"]), 1)
        self.assertEqual(self.call("GET", "/tasks?deleted=true&assignee=ben").json()["tasks"], [])

    def test_denied_without_valid_token(self):
        bad = (None, {}, {"Authorization": "test-token"}, {"Authorization": "Bearer nope"},
               {"Authorization": "Basic test-token"}, {"Authorization": "Bearer "})
        for headers in bad:
            for method, path in (("DELETE", "/tasks/1"), ("POST", "/tasks/1/restore"),
                                 ("GET", "/tasks?deleted=true")):
                with self.subTest(headers=headers, path=path):
                    self.assertEqual(self.call(method, path, headers=headers).status, 403)
        self.assertEqual(self.call("GET", "/tasks/1").status, 200)

    def test_denied_when_no_token_configured(self):
        for token in (None, "", "  "):
            self.app = make_app(token)
            for sent in ("Bearer ", "Bearer test-token"):
                headers = {"Authorization": sent}
                self.assertEqual(self.call("DELETE", "/tasks/1", headers=headers).status, 403)
                self.assertEqual(self.call("GET", "/tasks?deleted=true", headers=headers).status, 403)

    def test_bad_input_is_400(self):
        for value in ("", "1", "True", "yes"):
            self.assertEqual(self.call("GET", f"/tasks?deleted={value}").status, 400, value)
        self.call("DELETE", "/tasks/1")
        self.assertEqual(self.call("POST", "/tasks/1/restore", {"title": "x"}).status, 400)
        self.assertEqual(self.call("POST", "/tasks/1/restore", b"nope").status, 400)
        self.assertEqual(self.call("POST", f"/tasks/{'9' * 5000}/restore").status, 400)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "all", side_effect=RuntimeError("secret")):
            with self.assertLogs("taskboard.app", "ERROR"):
                res = self.call("GET", "/tasks")
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))


if __name__ == "__main__":
    unittest.main()
