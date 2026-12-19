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


class WebhookTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.app = App(clock=fixed_clock, send=lambda url, task: self.sent.append((url, task)))

    def hook(self, url="http://ops.example/hook"):
        return self.app.request("PUT", "/webhook", {"url": url})

    def test_set_and_validate(self):
        self.assertEqual(self.hook().status, 200)
        for bad in ({}, {"url": 5}, {"url": "ftp://x"}, {"url": "nope"}):
            self.assertEqual(self.app.request("PUT", "/webhook", bad).status, 400)

    def test_sends_on_transition_to_done_only(self):
        self.hook()
        self.app.request("POST", "/tasks", {"title": "a"})
        self.assertEqual(self.sent, [])
        self.app.request("PATCH", "/tasks/1", {"status": "done"})
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0][0], "http://ops.example/hook")
        self.assertEqual(self.sent[0][1]["status"], "done")
        self.app.request("PATCH", "/tasks/1", {"title": "b"})
        self.assertEqual(len(self.sent), 1)

    def test_sends_on_create_as_done_and_no_hook(self):
        self.app.request("POST", "/tasks", {"title": "a", "status": "done"})
        self.assertEqual(self.sent, [])
        self.hook()
        self.app.request("POST", "/tasks", {"title": "b", "status": "done"})
        self.assertEqual(len(self.sent), 1)

    def test_send_failure_does_not_fail_request(self):
        def boom(url, task):
            raise OSError("down")
        app = App(send=boom)
        app.request("PUT", "/webhook", {"url": "http://x.example"})
        self.assertEqual(app.request("POST", "/tasks", {"title": "a", "status": "done"}).status, 201)


if __name__ == "__main__":
    unittest.main()
