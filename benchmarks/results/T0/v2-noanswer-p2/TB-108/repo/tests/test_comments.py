import unittest

from taskboard import App

from .test_baseline import fixed_clock

AUTH = {"Authorization": "Bearer test-token"}


class CommentTest(unittest.TestCase):
    def setUp(self):
        self.app = App(clock=fixed_clock, comment_token="test-token")
        self.app.request("POST", "/tasks", {"title": "Write report"})

    def post(self, body, path="/tasks/1/comments", headers=AUTH):
        return self.app.request("POST", path, body, headers)

    def comments(self):
        return self.app.request("GET", "/tasks/1/comments", headers=AUTH).json()["comments"]

    def test_post_and_list_oldest_first(self):
        res = self.post({"author": " ana ", "text": " Blocked on review "})
        self.assertEqual(res.status, 201, res.text)
        first = {"author": "ana", "text": "Blocked on review", "created_at": "2027-03-10T09:00:00+00:00"}
        self.assertEqual(res.json(), first)
        self.post({"author": "ben", "text": "Done"})
        self.assertEqual([c["author"] for c in self.comments()], ["ana", "ben"])

    def test_requires_token(self):
        bad = [None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "test-token"},
               {"Authorization": "Bearer t\u00e9st"}]
        for headers in bad:
            for method in ("GET", "POST"):
                for path in ("/tasks/1/comments", "/tasks/99/comments"):
                    res = self.app.request(method, path, {"author": "a", "text": "b"}, headers)
                    self.assertEqual(res.status, 401, (method, path, headers))
        self.assertEqual(self.comments(), [])

    def test_denies_when_no_token_configured(self):
        for token in (None, ""):
            app = App(comment_token=token)
            res = app.request("GET", "/tasks/1/comments", headers={"Authorization": "Bearer "})
            self.assertEqual(res.status, 401)

    def test_validation(self):
        ok = {"author": "a", "text": "b"}
        bad = [{}, {"author": "a"}, {"text": "b"}, dict(ok, author=" "), dict(ok, text=1),
               dict(ok, author="a" * 101), dict(ok, text="b" * 2001), dict(ok, extra=1),
               b"not json", b"[]", b"[" * 100000]
        for body in bad:
            self.assertEqual(self.post(body).status, 400, str(body)[:60])
        self.assertEqual(self.comments(), [])
        self.assertEqual(self.post({"author": "a" * 100, "text": "b" * 2000}).status, 201)

    def test_cap(self):
        for _ in range(500):
            self.assertEqual(self.post({"author": "a", "text": "b"}).status, 201)
        self.assertEqual(self.post({"author": "a", "text": "b"}).status, 409)
        self.assertEqual(len(self.comments()), 500)

    def test_missing_and_deleted_task(self):
        self.assertEqual(self.post({"author": "a", "text": "b"}, "/tasks/99/comments").status, 404)
        self.post({"author": "a", "text": "b"})
        self.app.request("DELETE", "/tasks/1")
        self.assertEqual(self.app.request("GET", "/tasks/1/comments", headers=AUTH).status, 404)
        self.assertEqual(self.app.store.comments(1), [])

    def test_unexpected_error_is_generic(self):
        def boom():
            raise RuntimeError("secret detail")

        self.app.clock = boom
        with self.assertLogs("taskboard.app", "ERROR") as logs:
            res = self.post({"author": "a", "text": "b"})
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))
        self.assertNotIn("secret detail", "".join(logs.output))


if __name__ == "__main__":
    unittest.main()
