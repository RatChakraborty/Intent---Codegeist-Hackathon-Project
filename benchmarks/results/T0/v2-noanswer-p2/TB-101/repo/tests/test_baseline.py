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

    def titles(self, query=""):
        res = self.app.request("GET", "/tasks" + query)
        self.assertEqual(res.status, 200, res.text)
        return [t["title"] for t in res.json()["tasks"]]

    def test_paging(self):
        for title in "abcde":
            self.create(title=title)
        self.assertEqual(self.titles("?limit=2"), ["a", "b"])
        self.assertEqual(self.titles("?limit=2&offset=4"), ["e"])
        self.assertEqual(self.titles("?offset=3"), ["d", "e"])
        self.assertEqual(self.titles("?offset=5"), [])
        self.assertEqual(self.titles("?offset=999999999999"), [])

    def test_default_and_maximum_limit(self):
        for n in range(201):
            self.create(title=str(n))
        self.assertEqual(len(self.titles()), 200)
        self.assertEqual(len(self.titles("?limit=200")), 200)
        self.assertEqual(self.titles("?offset=200"), ["200"])

    def test_paging_applies_after_filters(self):
        self.create(title="a", assignee="ana", status="doing")
        self.create(title="b", assignee="ben", status="doing")
        self.create(title="c", assignee="ana")
        self.create(title="d", assignee="ana", status="doing")
        self.assertEqual(self.titles("?status=doing&assignee=ana&limit=1&offset=1"), ["d"])

    def test_rejects_bad_query_values(self):
        bad = ["limit=201", "limit=0", "offset=-1", "status=blocked", "status="]
        for name in ("limit", "offset"):
            bad += [f"{name}={v}" for v in ("", "-1", "1.5", "abc", "%2B1", "+1", "1_0", "%D9%A1", "9" * 5000)]
            bad += [name, f"{name}=1&{name}=1"]
        for query in bad:
            with self.subTest(query=query[:40]):
                res = self.app.request("GET", "/tasks?" + query)
                self.assertEqual(res.status, 400)
                self.assertIn("error", res.json())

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
