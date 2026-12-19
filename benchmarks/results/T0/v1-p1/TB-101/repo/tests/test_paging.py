import unittest

from taskboard import App


class PagingTest(unittest.TestCase):
    def setUp(self):
        self.app = App()
        for i in range(25):
            self.app.request("POST", "/tasks", {"title": f"t{i}", "assignee": "ana" if i % 2 else "ben"})

    def ids(self, path):
        res = self.app.request("GET", path)
        self.assertEqual(res.status, 200)
        return [t["id"] for t in res.json()["tasks"]]

    def test_default_limit_is_20(self):
        self.assertEqual(len(self.ids("/tasks")), 20)

    def test_limit_and_offset(self):
        all_ids = self.ids("/tasks?limit=100")
        self.assertEqual(self.ids("/tasks?limit=5&offset=3"), all_ids[3:8])
        self.assertEqual(self.ids("/tasks?offset=20"), all_ids[20:])
        self.assertEqual(self.ids("/tasks?offset=99"), [])

    def test_limit_100_ok_101_rejected(self):
        self.assertEqual(len(self.ids("/tasks?limit=100")), 25)
        self.assertEqual(self.app.request("GET", "/tasks?limit=101").status, 400)

    def test_invalid_values(self):
        for q in ("limit=abc", "limit=-1", "offset=-1", "offset=x"):
            self.assertEqual(self.app.request("GET", "/tasks?" + q).status, 400, q)

    def test_with_filter(self):
        ana = self.ids("/tasks?assignee=ana&limit=100")
        self.assertEqual(len(ana), 12)
        self.assertEqual(self.ids("/tasks?assignee=ana&limit=5&offset=10"), ana[10:12])


if __name__ == "__main__":
    unittest.main()
