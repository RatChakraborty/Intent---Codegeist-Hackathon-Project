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

    def test_overdue(self):
        # The clock is fixed at 2027-03-10 UTC.
        self.assertFalse(self.create()["overdue"])
        self.assertTrue(self.create(due="2027-03-09")["overdue"])
        self.assertFalse(self.create(due="2027-03-10")["overdue"])
        self.assertFalse(self.create(due="2027-03-11")["overdue"])
        self.assertFalse(self.create(due="2027-03-09", status="done")["overdue"])

    def test_overdue_in_list_get_and_update(self):
        task = self.create(due="2027-03-09")
        url = f"/tasks/{task['id']}"
        self.assertTrue(self.app.request("GET", url).json()["overdue"])
        self.assertTrue(self.app.request("GET", "/tasks").json()["tasks"][0]["overdue"])
        self.assertFalse(self.app.request("PATCH", url, {"status": "done"}).json()["overdue"])
        self.assertTrue(self.app.request("PATCH", url, {"status": "todo"}).json()["overdue"])
        self.assertFalse(self.app.request("PATCH", url, {"due": None}).json()["overdue"])

    def test_overdue_uses_utc_date(self):
        # 23:00 on the 9th at UTC-5 is already the 10th in UTC.
        self.app.clock = lambda: datetime(2027, 3, 9, 23, 0, tzinfo=timezone(timedelta(hours=-5)))
        self.assertTrue(self.create(due="2027-03-09")["overdue"])

    def test_rejects_invalid_due(self):
        task = self.create(due="2027-03-12")
        for due in ("tomorrow", "2027-02-30", "20270310", "2027-W10-3", "2027-3-9", "2027-03-09T00:00", 5):
            with self.subTest(due=due):
                self.assertEqual(self.app.request("POST", "/tasks", {"title": "a", "due": due}).status, 400)
                self.assertEqual(self.app.request("PATCH", f"/tasks/{task['id']}", {"due": due}).status, 400)
        self.assertEqual(self.app.request("GET", f"/tasks/{task['id']}").json()["due"], "2027-03-12")

    def test_overdue_is_read_only(self):
        res = self.app.request("POST", "/tasks", {"title": "a", "overdue": True})
        self.assertEqual(res.status, 400)

    def test_unknown_route(self):
        self.assertEqual(self.app.request("GET", "/nope").status, 404)
        self.assertEqual(self.app.request("PUT", "/tasks/1").status, 404)


if __name__ == "__main__":
    unittest.main()
