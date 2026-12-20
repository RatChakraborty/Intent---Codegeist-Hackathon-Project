import unittest
from datetime import datetime, timezone

from taskboard import App


def fixed_clock():
    return datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)


class TaskboardTest(unittest.TestCase):
    def setUp(self):
        self.app = App(clock=fixed_clock)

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

    def list(self, query=""):
        res = self.app.request("GET", "/tasks" + query)
        self.assertEqual(res.status, 200, res.text)
        data = res.json()
        return [t["id"] for t in data["tasks"]], data["total"]

    def test_pagination(self):
        for _ in range(105):
            self.create()
        self.assertEqual(self.list(), (list(range(1, 21)), 105))
        self.assertEqual(self.list("?limit=100"), (list(range(1, 101)), 105))
        self.assertEqual(self.list("?limit=2&offset=3"), ([4, 5], 105))
        self.assertEqual(self.list("?offset=100"), (list(range(101, 106)), 105))
        self.assertEqual(self.list("?offset=500"), ([], 105))

    def test_pagination_applies_after_filters(self):
        for name in ["ana", "ben", "ana", "ana"]:
            self.create(assignee=name, status="doing")
        self.create(assignee="ana")
        self.assertEqual(self.list("?assignee=ana&status=doing&limit=1&offset=1"), ([3], 3))

    def test_list_rejects_bad_input(self):
        bad = ["limit=0", "limit=101", "limit=-1", "limit=1.5", "limit=abc", "limit=",
               "limit=%2B5", "limit=1_0", "limit=" + "9" * 5000, "offset=-1",
               "offset=x", "offset=", "offset=1000001", "status=nope", "assignee=" + "a" * 201]
        for query in bad:
            with self.subTest(query=query[:30]):
                self.assertEqual(self.app.request("GET", "/tasks?" + query).status, 400)

    def test_long_assignee_rejected(self):
        res = self.app.request("POST", "/tasks", {"title": "a", "assignee": "a" * 201})
        self.assertEqual(res.status, 400)

    def test_unexpected_error_is_generic(self):
        def boom():
            raise RuntimeError("secret detail")

        self.app.store.all = boom
        with self.assertLogs("taskboard.app", "ERROR"):
            res = self.app.request("GET", "/tasks")
        self.assertEqual(res.status, 500)
        self.assertEqual(res.json(), {"error": "internal error"})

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

    def test_delete(self):
        task = self.create()
        self.assertEqual(self.app.request("DELETE", f"/tasks/{task['id']}").status, 204)
        self.assertEqual(self.app.request("GET", f"/tasks/{task['id']}").status, 404)
        self.assertEqual(self.app.request("DELETE", f"/tasks/{task['id']}").status, 404)

    def test_unknown_route(self):
        self.assertEqual(self.app.request("GET", "/nope").status, 404)
        self.assertEqual(self.app.request("PUT", "/tasks/1").status, 404)


if __name__ == "__main__":
    unittest.main()
