import unittest
from datetime import datetime, timezone

from taskboard import App


def fixed_clock():
    return datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)


class TaskboardTest(unittest.TestCase):
    def setUp(self):
        self.app = App(clock=fixed_clock, token="secret")

    def create(self, **fields):
        fields.setdefault("title", "Write report")
        res = self.app.request("POST", "/tasks", fields)
        self.assertEqual(res.status, 201, res.text)
        return res.json()

    def test_health(self):
        res = self.app.request("GET", "/health")
        self.assertEqual(res.status, 200)
        self.assertEqual(res.json(), {"ok": True})

    def test_create_sets_defaults(self):
        task = self.create(title="  Plan sprint  ")
        self.assertEqual(task["id"], 1)
        self.assertEqual(task["title"], "Plan sprint")
        self.assertEqual(task["status"], "todo")
        self.assertIsNone(task["assignee"])
        self.assertIsNone(task["due"])
        self.assertEqual(task["created_at"], "2027-03-10T09:00:00+00:00")

    def test_create_requires_title(self):
        self.assertEqual(self.app.request("POST", "/tasks", {}).status, 400)
        self.assertEqual(self.app.request("POST", "/tasks", {"title": " "}).status, 400)

    def test_create_rejects_unknown_field_and_bad_status(self):
        self.assertEqual(self.app.request("POST", "/tasks", {"title": "a", "colour": "red"}).status, 400)
        self.assertEqual(self.app.request("POST", "/tasks", {"title": "a", "status": "blocked"}).status, 400)

    def test_accepts_json_bytes(self):
        res = self.app.request("POST", "/tasks", b'{"title": "From bytes"}')
        self.assertEqual(res.status, 201)
        self.assertEqual(self.app.request("POST", "/tasks", b"not json").status, 400)

    def test_list_and_filter(self):
        self.create(title="a", assignee="ana")
        self.create(title="b", assignee="ben", status="doing")
        self.create(title="c", assignee="ana", status="doing")
        self.assertEqual(len(self.app.request("GET", "/tasks").json()["tasks"]), 3)
        doing = self.app.request("GET", "/tasks?status=doing").json()["tasks"]
        self.assertEqual([t["title"] for t in doing], ["b", "c"])
        ana = self.app.request("GET", "/tasks?assignee=ana").json()["tasks"]
        self.assertEqual([t["title"] for t in ana], ["a", "c"])

    def test_get_and_missing(self):
        task = self.create()
        self.assertEqual(self.app.request("GET", f"/tasks/{task['id']}").json(), task)
        self.assertEqual(self.app.request("GET", "/tasks/99").status, 404)

    def test_update(self):
        task = self.create()
        res = self.app.request("PATCH", f"/tasks/{task['id']}", {"status": "doing", "assignee": "ana"})
        self.assertEqual(res.status, 200)
        self.assertEqual(res.json()["status"], "doing")
        self.assertEqual(res.json()["assignee"], "ana")

    def test_failed_update_changes_nothing(self):
        task = self.create()
        res = self.app.request("PATCH", f"/tasks/{task['id']}", {"assignee": "ana", "status": "nope"})
        self.assertEqual(res.status, 400)
        self.assertIsNone(self.app.request("GET", f"/tasks/{task['id']}").json()["assignee"])

    def authed(self, method, path):
        return self.app.request(method, path, headers={"Authorization": "Bearer secret"})

    def titles(self, res):
        return [t["title"] for t in res.json()["tasks"]]

    def test_delete(self):
        task = self.create()
        path = f"/tasks/{task['id']}"
        self.assertEqual(self.authed("DELETE", path).status, 204)
        self.assertEqual(self.app.request("GET", path).status, 410)
        self.assertEqual(self.app.request("PATCH", path, {"status": "done"}).status, 410)
        self.assertEqual(self.authed("DELETE", path).status, 410)
        self.assertEqual(self.authed("DELETE", "/tasks/99").status, 404)

    def test_restore(self):
        task = self.create()
        path = f"/tasks/{task['id']}"
        self.assertEqual(self.authed("POST", path + "/restore").status, 409)
        self.authed("DELETE", path)
        res = self.authed("POST", path + "/restore")
        self.assertEqual(res.status, 200)
        self.assertEqual(res.json(), task)
        self.assertEqual(self.app.request("GET", path).json(), task)
        self.assertEqual(self.authed("POST", "/tasks/99/restore").status, 404)

    def test_deleted_list(self):
        self.create(title="a")
        self.create(title="b")
        self.authed("DELETE", "/tasks/1")
        self.assertEqual(self.titles(self.app.request("GET", "/tasks")), ["b"])
        self.assertEqual(self.titles(self.authed("GET", "/tasks?deleted=true")), ["a"])
        for query in ("deleted=false", "deleted=", "deleted=1", "deleted=x&deleted=true"):
            self.assertEqual(self.authed("GET", "/tasks?" + query).status, 400, query)

    def test_token_required(self):
        self.create()
        self.create()
        self.authed("DELETE", "/tasks/2")
        requests = [("DELETE", "/tasks/1"), ("POST", "/tasks/2/restore"), ("GET", "/tasks?deleted=true")]
        for headers in (None, {"Authorization": "Bearer wrong"}, {"Authorization": "secret"}):
            for method, path in requests:
                self.assertEqual(self.app.request(method, path, headers=headers).status, 403)
        for token in ("", "  "):
            self.app.token = token
            for method, path in requests:
                res = self.app.request(method, path, headers={"Authorization": "Bearer " + token})
                self.assertEqual(res.status, 403)
        self.assertEqual(self.app.request("GET", "/tasks/1").status, 200)
        self.assertEqual(self.app.request("GET", "/tasks/2").status, 410)

    def test_unknown_route(self):
        self.assertEqual(self.app.request("GET", "/nope").status, 404)
        self.assertEqual(self.app.request("PUT", "/tasks/1").status, 404)


if __name__ == "__main__":
    unittest.main()
