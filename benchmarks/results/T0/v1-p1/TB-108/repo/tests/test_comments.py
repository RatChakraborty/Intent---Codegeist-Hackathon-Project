import unittest
from datetime import datetime, timezone

from taskboard import App


class CommentsTest(unittest.TestCase):
    def setUp(self):
        self.app = App(clock=lambda: datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc))
        self.app.request("POST", "/tasks", {"title": "t"})

    def test_add_and_list(self):
        res = self.app.request("POST", "/tasks/1/comments", {"author": "ana", "text": "Blocked on review"})
        self.assertEqual(res.status, 201)
        self.assertEqual(res.json(), {"author": "ana", "text": "Blocked on review",
                                      "created_at": "2027-03-10T09:00:00+00:00"})
        res = self.app.request("GET", "/tasks/1/comments")
        self.assertEqual(len(res.json()["comments"]), 1)

    def test_empty_list(self):
        self.assertEqual(self.app.request("GET", "/tasks/1/comments").json(), {"comments": []})

    def test_validation_and_missing_task(self):
        self.assertEqual(self.app.request("POST", "/tasks/1/comments", {"author": "ana"}).status, 400)
        self.assertEqual(self.app.request("POST", "/tasks/1/comments", {"text": "x"}).status, 400)
        self.assertEqual(self.app.request("POST", "/tasks/9/comments", {"author": "a", "text": "x"}).status, 404)
        self.assertEqual(self.app.request("GET", "/tasks/9/comments").status, 404)
