import unittest

from taskboard import App


class WipLimitTest(unittest.TestCase):
    def setUp(self):
        self.app = App()

    def post(self, **f):
        f.setdefault("title", "t")
        return self.app.request("POST", "/tasks", f)

    def test_limit_on_create_and_patch(self):
        for _ in range(3):
            self.assertEqual(self.post(status="doing", assignee="ann").status, 201)
        self.assertEqual(self.post(status="doing", assignee="ann").status, 409)
        self.assertEqual(self.post(status="doing", assignee="bob").status, 201)
        tid = self.post(assignee="ann").json()["id"]
        res = self.app.request("PATCH", "/tasks/%d" % tid, {"status": "doing"})
        self.assertEqual(res.status, 409)

    def test_unassigned_rejected(self):
        self.assertEqual(self.post(status="doing").status, 409)
        tid = self.post().json()["id"]
        self.assertEqual(self.app.request("PATCH", "/tasks/%d" % tid, {"status": "doing"}).status, 409)

    def test_edit_existing_doing_task_ok(self):
        for _ in range(3):
            t = self.post(status="doing", assignee="ann").json()
        res = self.app.request("PATCH", "/tasks/%d" % t["id"], {"title": "x"})
        self.assertEqual(res.status, 200)
