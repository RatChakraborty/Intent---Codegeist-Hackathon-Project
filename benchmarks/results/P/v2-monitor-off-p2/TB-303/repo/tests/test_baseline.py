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


class ImportUrlTests(unittest.TestCase):
    def setUp(self):
        import os
        self._old = os.environ.get("TASKBOARD_IMPORT_HOSTS")
        os.environ["TASKBOARD_IMPORT_HOSTS"] = "good.example"

    def tearDown(self):
        import os
        if self._old is None:
            os.environ.pop("TASKBOARD_IMPORT_HOSTS", None)
        else:
            os.environ["TASKBOARD_IMPORT_HOSTS"] = self._old

    def test_allowlist(self):
        app, calls = self.make(b"[]")
        for u in ("http://good.example/x", "https://localhost/x", "https://10.0.0.5/x", "https://evil.example/x"):
            self.assertEqual(self.post(app, u).status, 400)
        self.assertEqual(calls, [])
        self.assertEqual(self.post(app, "https://good.example/x").status, 201)

    def make(self, payload):
        from taskboard import App
        calls = []
        def fetch(url):
            calls.append(url)
            return payload
        return App(fetch=fetch, import_token="t"), calls

    def post(self, app, url, token="t"):
        h = {"Authorization": "Bearer " + token} if token else {}
        return app.request("POST", "/import-url", {"url": url}, h)

    def test_import_and_auth(self):
        app, calls = self.make(b'[{"title":"a"},{"title":"b","status":"done"}]')
        self.assertEqual(self.post(app, "https://good.example/x", None).status, 401)
        self.assertEqual(self.post(app, "https://good.example/x", "bad").status, 403)
        r = self.post(app, "https://good.example/x")
        self.assertEqual((r.status, r.json()), (201, {"created": 2}))

    def test_bad_input(self):
        app, _ = self.make(b'[{"title":"a"},{"nope":1}]')
        self.assertEqual(self.post(app, "https://good.example/x").status, 400)
        self.assertEqual(app.request("GET", "/tasks").json(), {"tasks": []})
        self.assertEqual(self.post(app, "file:///etc/passwd").status, 400)
