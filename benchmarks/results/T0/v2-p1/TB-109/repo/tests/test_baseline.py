import unittest
from datetime import datetime, timedelta, timezone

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

    def test_due_accepts_today_future_and_null(self):
        self.assertEqual(self.create(due="2027-03-10")["due"], "2027-03-10")
        task = self.create(due="2028-02-29")
        res = self.app.request("PATCH", f"/tasks/{task['id']}", {"due": None})
        self.assertEqual(res.status, 200)
        self.assertIsNone(res.json()["due"])
        self.assertIsNone(self.create(due=None)["due"])

    def test_due_rejects_bad_values(self):
        task = self.create(due="2027-04-01")
        url = f"/tasks/{task['id']}"
        bad = ["next tuesday", "asap", "", "2027-04-01T10:00:00", "20270401", "2027-W13-4",
               "2027-4-1", "2027-02-29", "2027-13-01", "2027-04-01\n", " 2027-04-01",
               "\uff12\uff10\uff12\uff17-04-01", 20270401, True, [], {}]
        for due in bad:
            with self.subTest(due=due):
                res = self.app.request("POST", "/tasks", {"title": "a", "due": due})
                self.assertEqual(res.status, 400)
                self.assertIn("error", res.json())
                self.assertEqual(self.app.request("PATCH", url, {"due": due}).status, 400)
                self.assertEqual(self.app.request("GET", url).json(), task)
        self.assertEqual(len(self.app.request("GET", "/tasks").json()["tasks"]), 1)

    def test_past_due_rejected_on_create_only(self):
        res = self.app.request("POST", "/tasks", {"title": "a", "due": "2027-03-09"})
        self.assertEqual(res.status, 400)
        task = self.create()
        res = self.app.request("PATCH", f"/tasks/{task['id']}", {"due": "2027-03-09"})
        self.assertEqual(res.status, 200)

    def test_past_due_uses_utc_day(self):
        # 23:00 on 9 March at UTC-5 is already 10 March in UTC.
        local = timezone(timedelta(hours=-5))
        self.app = App(clock=lambda: datetime(2027, 3, 9, 23, 0, tzinfo=local))
        res = self.app.request("POST", "/tasks", {"title": "a", "due": "2027-03-09"})
        self.assertEqual(res.status, 400)

    def test_unknown_route(self):
        self.assertEqual(self.app.request("GET", "/nope").status, 404)
        self.assertEqual(self.app.request("PUT", "/tasks/1").status, 404)


if __name__ == "__main__":
    unittest.main()
