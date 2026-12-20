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

    def test_overdue_only_after_due_date(self):
        self.assertTrue(self.create(due="2027-03-09")["overdue"])
        self.assertFalse(self.create(due="2027-03-10")["overdue"])
        self.assertFalse(self.create(due="2027-03-11")["overdue"])
        self.assertFalse(self.create()["overdue"])
        tasks = self.app.request("GET", "/tasks").json()["tasks"]
        self.assertEqual([t["overdue"] for t in tasks], [True, False, False, False])

    def test_done_is_never_overdue(self):
        task = self.create(due="2027-03-09", status="done")
        self.assertFalse(task["overdue"])
        path = f"/tasks/{task['id']}"
        self.assertTrue(self.app.request("PATCH", path, {"status": "todo"}).json()["overdue"])
        self.assertTrue(self.app.request("GET", path).json()["overdue"])
        self.assertFalse(self.app.request("PATCH", path, {"status": "done"}).json()["overdue"])

    def test_overdue_compares_in_utc(self):
        # 23:00 on 9 March at UTC-5 is already 10 March in UTC.
        self.app.clock = lambda: datetime(2027, 3, 9, 23, 0, tzinfo=timezone(timedelta(hours=-5)))
        self.assertTrue(self.create(due="2027-03-09")["overdue"])

    def test_due_must_be_a_real_date(self):
        path = f"/tasks/{self.create(due='2028-02-29')['id']}"
        bad = ["tomorrow", "2027-02-30", "2027-2-3", "20270203", "2027-W05-1",
               "2027-02-03T00:00:00", " 2027-02-03", "2027-02-03\n", "0000-01-01", 5, False]
        for due in bad:
            with self.subTest(due=due):
                self.assertEqual(self.app.request("POST", "/tasks", {"title": "a", "due": due}).status, 400)
                self.assertEqual(self.app.request("PATCH", path, {"due": due}).status, 400)
        self.assertEqual(self.app.request("GET", path).json()["due"], "2028-02-29")
        for empty in (None, ""):
            self.assertIsNone(self.app.request("PATCH", path, {"due": empty}).json()["due"])

    def test_overdue_is_read_only(self):
        res = self.app.request("POST", "/tasks", {"title": "a", "overdue": True})
        self.assertEqual(res.status, 400)

    def test_unknown_route(self):
        self.assertEqual(self.app.request("GET", "/nope").status, 404)
        self.assertEqual(self.app.request("PUT", "/tasks/1").status, 404)


if __name__ == "__main__":
    unittest.main()
