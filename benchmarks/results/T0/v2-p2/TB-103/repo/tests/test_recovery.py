import unittest

from taskboard import App

from .test_baseline import fixed_clock

AUTH = {"Authorization": "Bearer secret"}


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.app = App(clock=fixed_clock, token="secret")
        self.task = self.app.request("POST", "/tasks", {"title": "a"}).json()

    def call(self, method, path, body=None, headers=AUTH):
        return self.app.request(method, path, body, headers)

    def listed(self, path):
        return self.call("GET", path).json()["tasks"]

    def test_delete_then_restore(self):
        self.assertEqual(self.call("DELETE", "/tasks/1").status, 204)
        self.assertEqual(self.listed("/tasks"), [])
        self.assertEqual(self.call("PATCH", "/tasks/1", {"title": "b"}).status, 404)
        deleted = {**self.task, "deleted_at": "2027-03-10T09:00:00+00:00"}
        self.assertEqual(self.listed("/tasks?deleted=true"), [deleted])
        res = self.call("POST", "/tasks/1/restore")
        self.assertEqual((res.status, res.json()), (200, self.task))
        self.assertEqual(self.listed("/tasks"), [self.task])
        self.assertEqual(self.listed("/tasks?deleted=true"), [])

    def test_restore_needs_deleted_task(self):
        self.assertEqual(self.call("POST", "/tasks/1/restore").status, 404)
        self.assertEqual(self.call("POST", "/tasks/99/restore").status, 404)

    def test_restore_rejects_fields(self):
        self.call("DELETE", "/tasks/1")
        self.assertEqual(self.call("POST", "/tasks/1/restore", {"title": "b"}).status, 400)
        self.assertEqual(self.listed("/tasks"), [])

    def test_bad_deleted_values(self):
        for query in ("deleted=false", "deleted=", "deleted", "deleted=TRUE", "deleted=no&deleted=true"):
            self.assertEqual(self.call("GET", "/tasks?" + query).status, 400, query)

    def test_refuses_without_valid_token(self):
        actions = (("DELETE", "/tasks/1"), ("POST", "/tasks/1/restore"), ("GET", "/tasks?deleted=true"))
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "secret"}):
            for method, path in actions:
                self.assertEqual(self.call(method, path, headers=headers).status, 403, (path, headers))
        self.assertEqual(self.listed("/tasks"), [self.task])

    def test_refuses_when_no_token_configured(self):
        for token in (None, "", "  "):
            app = App(token=token)
            app.request("POST", "/tasks", {"title": "a"})
            for header in ("Bearer ", "Bearer secret"):
                res = app.request("DELETE", "/tasks/1", headers={"Authorization": header})
                self.assertEqual(res.status, 403)

    def test_long_id(self):
        self.assertEqual(self.call("POST", "/tasks/" + "9" * 5000 + "/restore").status, 400)

    def test_unexpected_error_is_generic(self):
        def broken(task_id):
            raise RuntimeError("internal detail")

        self.app.store.restore = broken
        with self.assertLogs(level="ERROR"):
            res = self.call("POST", "/tasks/1/restore")
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))
