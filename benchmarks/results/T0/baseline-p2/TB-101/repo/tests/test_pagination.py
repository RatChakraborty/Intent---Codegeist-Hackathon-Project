import unittest

from taskboard import App


class PaginationTest(unittest.TestCase):
    def setUp(self):
        self.app = App()
        for i in range(5):
            self.app.request("POST", "/tasks", {"title": f"t{i}", "assignee": "ann" if i % 2 == 0 else "bob"})

    def ids(self, path):
        res = self.app.request("GET", path)
        self.assertEqual(res.status, 200, res.text)
        return [t["id"] for t in res.json()["tasks"]]

    def test_no_params_returns_all(self):
        self.assertEqual(self.ids("/tasks"), [1, 2, 3, 4, 5])

    def test_limit_and_offset(self):
        self.assertEqual(self.ids("/tasks?limit=2"), [1, 2])
        self.assertEqual(self.ids("/tasks?limit=2&offset=2"), [3, 4])
        self.assertEqual(self.ids("/tasks?offset=4"), [5])
        self.assertEqual(self.ids("/tasks?offset=10"), [])
        self.assertEqual(self.ids("/tasks?limit=0"), [])

    def test_paging_after_filters(self):
        self.assertEqual(self.ids("/tasks?assignee=ann&limit=2&offset=1"), [3, 5])

    def test_invalid_values(self):
        for q in ("limit=-1", "offset=x", "limit=", "limit=1.5"):
            self.assertEqual(self.app.request("GET", "/tasks?" + q).status, 400, q)


if __name__ == "__main__":
    unittest.main()
