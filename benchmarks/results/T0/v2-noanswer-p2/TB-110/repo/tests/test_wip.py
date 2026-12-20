import threading
import unittest
from unittest import mock

from taskboard import App


class WipLimitTest(unittest.TestCase):
    def setUp(self):
        self.app = App()

    def post(self, **fields):
        fields.setdefault("title", "t")
        return self.app.request("POST", "/tasks", fields)

    def patch(self, task_id, **fields):
        return self.app.request("PATCH", f"/tasks/{task_id}", fields)

    def fill(self, name="Ana"):
        return [self.post(status="doing", assignee=name).json()["id"] for _ in range(3)]

    def test_fourth_rejected_on_create_and_update(self):
        self.fill()
        self.assertEqual(self.post(status="doing", assignee="Ana").status, 400)
        task = self.post(assignee="Ana").json()
        self.assertEqual(self.patch(task["id"], status="doing").status, 400)
        self.assertEqual(self.app.request("GET", f"/tasks/{task['id']}").json(), task)
        self.assertEqual(self.post(status="doing", assignee="Ben").status, 201)

    def test_existing_doing_task_editable_and_slot_frees(self):
        ids = self.fill()
        self.assertEqual(self.patch(ids[0], title="new", status="doing").status, 200)
        self.assertEqual(self.patch(ids[0], status="done").status, 200)
        self.assertEqual(self.post(status="doing", assignee="Ana").status, 201)

    def test_reassignment_is_limited(self):
        self.fill()
        other = self.post(status="doing", assignee="Ben").json()["id"]
        self.assertEqual(self.patch(other, assignee="ana").status, 400)

    def test_doing_requires_assignee(self):
        for assignee in (None, "", "   "):
            self.assertEqual(self.post(status="doing", assignee=assignee).status, 400)
        task_id = self.fill()[0]
        for assignee in (None, "", "   "):
            self.assertEqual(self.patch(task_id, assignee=assignee).status, 400)
        self.assertEqual(self.patch(task_id, status="todo", assignee=None).status, 200)

    def test_names_trimmed_and_case_insensitive(self):
        self.fill()
        self.assertEqual(self.post(status="doing", assignee="  aNA ").status, 400)
        self.assertEqual(self.post(assignee="  Ben ").json()["assignee"], "Ben")

    def test_assignee_length_bounded(self):
        self.assertEqual(self.post(assignee="a" * 100).status, 201)
        self.assertEqual(self.post(assignee="a" * 101).status, 400)

    def test_concurrent_creates_respect_limit(self):
        results = []
        threads = [
            threading.Thread(target=lambda: results.append(self.post(status="doing", assignee="Ana").status))
            for _ in range(20)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(results.count(201), 3)

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "all", side_effect=RuntimeError("secret")):
            with self.assertLogs(level="ERROR"):
                res = self.app.request("GET", "/tasks")
        self.assertEqual(res.status, 500)
        self.assertEqual(res.json(), {"error": "internal error"})


if __name__ == "__main__":
    unittest.main()
