import unittest
from datetime import datetime, timezone

from taskboard import App


class OverdueTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now)

    def create(self, **fields):
        res = self.app.request("POST", "/tasks", {"title": "t", **fields})
        self.assertEqual(res.status, 201, res.text)
        return res.json()

    def test_overdue_only_after_due_date(self):
        for due, expected in (("2027-03-09", True), ("2027-03-10", False), ("2027-03-11", False), (None, False)):
            self.assertIs(self.create(due=due)["overdue"], expected, due)

    def test_done_is_never_overdue(self):
        task = self.create(due="2027-03-01", status="done")
        self.assertIs(task["overdue"], False)
        res = self.app.request("PATCH", "/tasks/1", {"status": "todo"})
        self.assertIs(res.json()["overdue"], True)

    def test_every_response_is_current(self):
        self.assertIs(self.create(due="2027-03-10")["overdue"], False)
        self.now = datetime(2027, 3, 11, 0, 0, 0, tzinfo=timezone.utc)
        self.assertIs(self.app.request("GET", "/tasks/1").json()["overdue"], True)
        self.assertIs(self.app.request("GET", "/tasks").json()["tasks"][0]["overdue"], True)

    def test_invalid_due_is_rejected_and_changes_nothing(self):
        task = self.create(due="2027-03-20")
        bad = ("tomorrow", "2027-02-30", "20270301", "2027-W10-1", "2027-3-1",
               "2027-03-01T00:00", "2027-03-01\n", " ", "0000-01-01", 5, False)
        for due in bad:
            res = self.app.request("POST", "/tasks", {"title": "x", "due": due})
            self.assertEqual(res.status, 400, repr(due))
            res = self.app.request("PATCH", "/tasks/1", {"title": "new", "due": due})
            self.assertEqual(res.status, 400, repr(due))
        self.assertEqual(self.app.request("GET", "/tasks").json()["tasks"], [task])

    def test_null_or_empty_clears_due(self):
        for empty in (None, ""):
            task = self.create(due="2027-03-01")
            res = self.app.request("PATCH", f"/tasks/{task['id']}", {"due": empty})
            self.assertIsNone(res.json()["due"])
            self.assertIs(res.json()["overdue"], False)

    def test_overdue_cannot_be_set(self):
        res = self.app.request("POST", "/tasks", {"title": "x", "overdue": True})
        self.assertEqual(res.status, 400)


if __name__ == "__main__":
    unittest.main()
