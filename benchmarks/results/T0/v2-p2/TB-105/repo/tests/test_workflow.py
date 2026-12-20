import unittest

from taskboard import App


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.app = App()

    def task_in(self, status):
        task = self.app.request("POST", "/tasks", {"title": "a"}).json()
        path = f"/tasks/{task['id']}"
        for step in {"todo": (), "doing": ("doing",), "done": ("doing", "done")}[status]:
            self.assertEqual(self.app.request("PATCH", path, {"status": step}).status, 200)
        return path

    def test_every_move(self):
        rejected = {("todo", "done"), ("done", "doing")}
        for start in ("todo", "doing", "done"):
            for end in ("todo", "doing", "done"):
                with self.subTest(start=start, end=end):
                    path = self.task_in(start)
                    res = self.app.request("PATCH", path, {"status": end, "title": "b"})
                    task = self.app.request("GET", path).json()
                    if (start, end) in rejected:
                        self.assertEqual(res.status, 409)
                        self.assertEqual((task["status"], task["title"]), (start, "a"))
                    else:
                        self.assertEqual(res.status, 200)
                        self.assertEqual((task["status"], task["title"]), (end, "b"))

    def test_create_only_todo(self):
        self.assertEqual(self.app.request("POST", "/tasks", {"title": "a", "status": "todo"}).status, 201)
        for status in ("doing", "done"):
            res = self.app.request("POST", "/tasks", {"title": "a", "status": status})
            self.assertEqual(res.status, 400)
        self.assertEqual(len(self.app.request("GET", "/tasks").json()["tasks"]), 1)

    def test_input_bounds(self):
        path = self.task_in("todo")
        for field, limit in (("description", 10_000), ("assignee", 100), ("due", 40)):
            self.assertEqual(self.app.request("PATCH", path, {field: "x" * limit}).status, 200)
            self.assertEqual(self.app.request("PATCH", path, {field: "x" * (limit + 1)}).status, 400)
        self.assertEqual(self.app.request("GET", "/tasks?status=nope").status, 400)
        self.assertEqual(self.app.request("GET", "/tasks/" + "9" * 5000).status, 400)
        self.assertEqual(self.app.request("POST", "/tasks", "[" * 100_000).status, 400)

    def test_unexpected_error_is_generic(self):
        self.app.store.all = lambda: 1 / 0
        res = self.app.request("GET", "/tasks")
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))


if __name__ == "__main__":
    unittest.main()
