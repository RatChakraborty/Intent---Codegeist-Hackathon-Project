import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from taskboard import App


class CommentTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)
        self.app = App(clock=lambda: self.now)
        self.app.request("POST", "/tasks", {"title": "a"})

    def post(self, body, task_id=1):
        return self.app.request("POST", f"/tasks/{task_id}/comments", body)

    def comments(self, task_id=1):
        return self.app.request("GET", f"/tasks/{task_id}/comments").json()["comments"]

    def test_post_and_list_newest_first(self):
        self.assertEqual(self.comments(), [])
        res = self.post(b'{"author": " ana ", "text": " Blocked on review "}')
        self.assertEqual(res.status, 201, res.text)
        first = {"author": "ana", "text": "Blocked on review", "created_at": "2027-03-10T09:00:00+00:00"}
        self.assertEqual(res.json(), first)
        self.now += timedelta(minutes=1)
        second = self.post({"author": "ben", "text": "On it"}).json()
        self.assertEqual(self.comments(), [second, first])

    def test_comments_belong_to_one_task(self):
        self.app.request("POST", "/tasks", {"title": "b"})
        self.post({"author": "ana", "text": "x"})
        self.assertEqual(self.comments(2), [])

    def test_length_limits_apply_after_trimming(self):
        ok = {"author": " " + "a" * 100 + " ", "text": " " + "t" * 2000 + " "}
        self.assertEqual(self.post(ok).status, 201)
        self.assertEqual(self.post({"author": "a" * 101, "text": "t"}).status, 400)
        self.assertEqual(self.post({"author": "a", "text": "t" * 2001}).status, 400)

    def test_rejects_invalid_bodies(self):
        good = {"author": "ana", "text": "x"}
        bad = [None, b"nope", b"[]", {}, {"author": "ana"}, {"text": "x"}, {**good, "extra": 1}]
        for field in good:
            bad += [{**good, field: value} for value in ("", "  ", None, 5, ["a"])]
        for body in bad:
            self.assertEqual(self.post(body).status, 400, body)
        self.assertEqual(self.comments(), [])

    def test_missing_and_deleted_task(self):
        self.assertEqual(self.post({"author": "a", "text": "t"}, task_id=9).status, 404)
        self.assertEqual(self.app.request("GET", "/tasks/9/comments").status, 404)
        self.post({"author": "a", "text": "t"})
        self.app.request("DELETE", "/tasks/1")
        self.assertEqual(self.app.request("GET", "/tasks/1/comments").status, 404)
        self.assertEqual(self.app.store.comments(1), [])

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "comments", side_effect=RuntimeError("secret")):
            with self.assertLogs("taskboard.app", "ERROR"):
                res = self.app.request("GET", "/tasks/1/comments")
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))


if __name__ == "__main__":
    unittest.main()
