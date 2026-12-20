import unittest
from datetime import datetime, timezone

from taskboard import App


class OverdueTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now)

    def create(self, **fields):
        res = self.app.request("POST", "/tasks", {"title": "a", **fields})
        self.assertEqual(res.status, 201, res.text)
        return res.json()

    def test_only_after_due_date(self):
        self.assertTrue(self.create(due="2027-03-09")["overdue"])
        self.assertFalse(self.create(due="2027-03-10")["overdue"])
        self.assertFalse(self.create(due="2027-03-11")["overdue"])
        self.assertFalse(self.create()["overdue"])

    def test_done_is_never_overdue(self):
        self.assertFalse(self.create(due="2027-03-09", status="done")["overdue"])

    def test_every_response_is_current(self):
        task = self.create(due="2027-03-10")
        path = f"/tasks/{task['id']}"
        self.now = datetime(2027, 3, 11, 0, 0, 0, tzinfo=timezone.utc)
        self.assertTrue(self.app.request("GET", path).json()["overdue"])
        self.assertTrue(self.app.request("GET", "/tasks").json()["tasks"][0]["overdue"])
        self.assertTrue(self.app.request("PATCH", path, {"title": "b"}).json()["overdue"])
        self.assertFalse(self.app.request("PATCH", path, {"status": "done"}).json()["overdue"])

    def test_invalid_due_is_rejected_and_changes_nothing(self):
        task = self.create(due="2027-03-09")
        path = f"/tasks/{task['id']}"
        bad = ["tomorrow", "2027-02-30", "20270309", "2027-3-9", "2027-W10-2",
               "2027-03-09T00:00:00", "2027-03-09\n", " ", "0000-01-01", 5]
        for due in bad:
            with self.subTest(due=due):
                res = self.app.request("PATCH", path, {"title": "changed", "due": due})
                self.assertEqual(res.status, 400)
                self.assertEqual(self.app.request("POST", "/tasks", {"title": "a", "due": due}).status, 400)
        self.assertEqual(self.app.request("GET", "/tasks").json()["tasks"], [task])

    def test_clearing_due(self):
        for empty in (None, ""):
            task = self.create(due="2027-03-09")
            res = self.app.request("PATCH", f"/tasks/{task['id']}", {"due": empty}).json()
            self.assertIsNone(res["due"])
            self.assertFalse(res["overdue"])

    def test_overdue_is_read_only(self):
        res = self.app.request("POST", "/tasks", {"title": "a", "overdue": True})
        self.assertEqual(res.status, 400)


if __name__ == "__main__":
    unittest.main()
