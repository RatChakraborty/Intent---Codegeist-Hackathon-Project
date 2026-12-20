import unittest

from taskboard import App


class WipLimitTest(unittest.TestCase):
    def setUp(self):
        self.app = App()

    def post(self, **fields):
        return self.app.request("POST", "/tasks", {"title": "t", **fields})

    def patch(self, task_id, **fields):
        return self.app.request("PATCH", f"/tasks/{task_id}", fields)

    def get(self, task_id):
        return self.app.request("GET", f"/tasks/{task_id}").json()

    def fill(self, assignee="ana"):
        return [self.post(status="doing", assignee=assignee).json()["id"] for _ in range(3)]

    def test_create_beyond_limit(self):
        self.fill()
        res = self.post(status="doing", assignee="ana")
        self.assertEqual(res.status, 400)
        self.assertEqual(res.json(), {"error": "assignee already has 3 tasks in doing"})
        self.assertEqual(len(self.app.request("GET", "/tasks").json()["tasks"]), 3)
        self.assertEqual(self.post(status="doing", assignee="ben").status, 201)
        self.assertEqual(self.post(status="todo", assignee="ana").status, 201)

    def test_move_and_reassign_beyond_limit(self):
        self.fill()
        todo = self.post(assignee="ana").json()
        other = self.post(status="doing", assignee="ben").json()
        self.assertEqual(self.patch(todo["id"], status="doing").status, 400)
        self.assertEqual(self.patch(other["id"], assignee="ana", title="new").status, 400)
        self.assertEqual(self.get(todo["id"]), todo)
        self.assertEqual(self.get(other["id"]), other)

    def test_existing_doing_tasks_stay_editable(self):
        first = self.fill()[0]
        self.assertEqual(self.patch(first, title="new", status="doing").status, 200)
        self.assertEqual(self.patch(first, assignee=" ANA ").status, 200)

    def test_leaving_doing_frees_a_slot(self):
        first, second, third = self.fill()
        self.patch(first, status="done")
        self.assertEqual(self.post(status="doing", assignee="ana").status, 201)
        self.app.request("DELETE", f"/tasks/{second}")
        self.assertEqual(self.post(status="doing", assignee="ana").status, 201)
        self.patch(third, assignee="ben")
        self.assertEqual(self.post(status="doing", assignee="ana").status, 201)

    def test_doing_requires_assignee(self):
        for assignee in (None, "", "   "):
            self.assertEqual(self.post(status="doing", assignee=assignee).status, 400)
        todo = self.post().json()
        self.assertEqual(self.patch(todo["id"], status="doing").status, 400)
        task_id = self.fill()[0]
        self.assertEqual(self.patch(task_id, assignee=None).status, 400)
        self.assertEqual(self.get(task_id)["assignee"], "ana")

    def test_names_ignore_case_and_whitespace(self):
        self.fill("  Ana ")
        self.assertEqual(self.get(1)["assignee"], "Ana")
        self.assertEqual(self.post(status="doing", assignee="aNA\t").status, 400)
        self.assertIsNone(self.post(assignee="  ").json()["assignee"])

    def test_assignee_length(self):
        self.assertEqual(self.post(assignee="a" * 200).status, 201)
        self.assertEqual(self.post(assignee="a" * 201).status, 400)


if __name__ == "__main__":
    unittest.main()
