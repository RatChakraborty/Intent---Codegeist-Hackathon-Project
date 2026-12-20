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

    def fill(self, assignee="ana"):
        return [self.post(status="doing", assignee=assignee).json()["id"] for _ in range(3)]

    def test_create_over_limit_rejected_and_not_stored(self):
        self.fill()
        self.assertEqual(self.post(status="doing", assignee="ana").status, 409)
        self.assertEqual(len(self.app.request("GET", "/tasks").json()["tasks"]), 3)
        self.assertEqual(self.post(status="doing", assignee="ben").status, 201)
        self.assertEqual(self.post(assignee="ana").status, 201)

    def test_move_over_limit_changes_nothing(self):
        self.fill()
        task = self.post(assignee="ana").json()
        self.assertEqual(self.patch(task["id"], status="doing", title="new").status, 409)
        self.assertEqual(self.app.request("GET", f"/tasks/{task['id']}").json(), task)

    def test_reassigning_a_doing_task_is_limited(self):
        self.fill()
        other = self.post(status="doing", assignee="ben").json()["id"]
        self.assertEqual(self.patch(other, assignee="ana").status, 409)

    def test_edits_to_existing_doing_tasks_work_at_limit(self):
        first = self.fill()[0]
        res = self.patch(first, title="renamed", status="doing", assignee=" ANA ")
        self.assertEqual(res.status, 200)
        self.assertEqual(res.json()["assignee"], "ANA")

    def test_finishing_frees_a_slot(self):
        first = self.fill()[0]
        self.patch(first, status="done")
        self.assertEqual(self.post(status="doing", assignee="ana").status, 201)

    def test_case_and_whitespace_are_the_same_person(self):
        self.fill()
        self.assertEqual(self.post(status="doing", assignee="  Ana ").status, 409)

    def test_unassigned_cannot_move_into_doing(self):
        for assignee in (None, "", "   "):
            self.assertEqual(self.post(status="doing", assignee=assignee).status, 409)
        task = self.post().json()["id"]
        self.assertEqual(self.patch(task, status="doing").status, 409)
        self.assertEqual(self.patch(task, status="doing", assignee="ana").status, 200)

    def test_assignee_length_is_bounded(self):
        self.assertEqual(self.post(assignee="a" * 100).status, 201)
        self.assertEqual(self.post(assignee="a" * 101).status, 400)


if __name__ == "__main__":
    unittest.main()
