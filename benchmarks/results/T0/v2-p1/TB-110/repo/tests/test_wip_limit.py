import unittest

from taskboard import App


class WipLimitTest(unittest.TestCase):
    def setUp(self):
        self.app = App()

    def post(self, **fields):
        fields.setdefault("title", "t")
        return self.app.request("POST", "/tasks", fields)

    def patch(self, task_id, **fields):
        return self.app.request("PATCH", f"/tasks/{task_id}", fields)

    def fill(self, name="ana"):
        return [self.post(status="doing", assignee=name).json()["id"] for _ in range(3)]

    def test_create_and_move_over_limit(self):
        self.fill()
        self.assertEqual(self.post(status="doing", assignee="ana").status, 409)
        task = self.post(assignee="ana").json()
        self.assertEqual(self.patch(task["id"], status="doing").status, 409)
        self.assertEqual(self.app.request("GET", f"/tasks/{task['id']}").json(), task)
        self.assertEqual(self.post(status="doing", assignee="ben").status, 201)

    def test_finishing_frees_a_slot(self):
        first = self.fill()[0]
        self.patch(first, status="done")
        self.assertEqual(self.post(status="doing", assignee="ana").status, 201)

    def test_edits_at_limit_are_allowed(self):
        first = self.fill()[0]
        self.assertEqual(self.patch(first, title="new", status="doing").status, 200)
        self.assertEqual(self.patch(first, assignee=" ANA ").json()["assignee"], " ANA ")

    def test_reassigning_a_doing_task(self):
        self.fill()
        other = self.post(status="doing", assignee="ben").json()["id"]
        self.assertEqual(self.patch(other, assignee="ana").status, 409)

    def test_same_person_ignores_case_and_whitespace(self):
        self.fill("Ana")
        self.assertEqual(self.post(status="doing", assignee="  aNA ").status, 409)
        listed = self.app.request("GET", "/tasks?assignee=ana").json()["tasks"]
        self.assertEqual(listed, [])

    def test_unassigned_cannot_enter_doing(self):
        for assignee in (None, "", "   "):
            self.assertEqual(self.post(status="doing", assignee=assignee).status, 409)
        task = self.post().json()["id"]
        self.assertEqual(self.patch(task, status="doing").status, 409)

    def test_input_bounds(self):
        self.assertEqual(self.post(assignee="a" * 101).status, 400)
        self.assertEqual(self.post(description="a" * 10_001).status, 400)
        self.assertEqual(self.post(due="a" * 101).status, 400)
        self.assertEqual(self.app.request("GET", "/tasks?status=nope").status, 400)
        self.assertEqual(self.app.request("POST", "/tasks", "[" * 100_000).status, 400)


if __name__ == "__main__":
    unittest.main()
