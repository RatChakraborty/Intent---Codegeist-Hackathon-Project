import unittest

from taskboard import App


class SearchTest(unittest.TestCase):
    def setUp(self):
        self.app = App()
        for t in (
            {"title": "Write report", "description": "quarterly", "assignee": "ann"},
            {"title": "Plan sprint", "description": "REPORT review", "status": "doing"},
            {"title": "Fix bug", "assignee": "ann", "status": "doing"},
        ):
            self.assertEqual(self.app.request("POST", "/tasks", t).status, 201)

    def ids(self, path):
        return [t["id"] for t in self.app.request("GET", path).json()["tasks"]]

    def test_matches_title_and_description_case_insensitive(self):
        self.assertEqual(self.ids("/tasks?q=report"), [1, 2])

    def test_combines_with_filters(self):
        self.assertEqual(self.ids("/tasks?q=report&assignee=ann"), [1])
        self.assertEqual(self.ids("/tasks?q=report&status=doing"), [2])

    def test_no_match_and_blank(self):
        self.assertEqual(self.ids("/tasks?q=zzz"), [])
        self.assertEqual(self.ids("/tasks?q="), [1, 2, 3])
