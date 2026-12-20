import unittest

from taskboard import App


class PaginationTest(unittest.TestCase):
    def setUp(self):
        self.app = App()
        for i in range(105):
            fields = {"title": str(i + 1), "assignee": "ana" if i % 2 == 0 else "ben"}
            self.assertEqual(self.app.request("POST", "/tasks", fields).status, 201)

    def page(self, query=""):
        res = self.app.request("GET", "/tasks" + query)
        self.assertEqual(res.status, 200, res.text)
        data = res.json()
        return [t["id"] for t in data["tasks"]], data["total"]

    def test_no_limit_returns_everything(self):
        self.assertEqual(self.page(), (list(range(1, 106)), 105))
        self.assertEqual(self.page("?offset=103"), ([104, 105], 105))

    def test_limit_and_offset(self):
        self.assertEqual(self.page("?limit=2"), ([1, 2], 105))
        self.assertEqual(self.page("?limit=2&offset=2"), ([3, 4], 105))
        self.assertEqual(self.page("?limit=100"), (list(range(1, 101)), 105))
        self.assertEqual(self.page("?limit=10&offset=105"), ([], 105))
        self.assertEqual(self.page("?offset=1000000000"), ([], 105))

    def test_filters_apply_before_paging(self):
        self.assertEqual(self.page("?assignee=ana&limit=2&offset=1"), ([3, 5], 53))
        self.assertEqual(self.page("?status=done&limit=2"), ([], 0))

    def test_bad_values_are_rejected(self):
        bad = ["", "-1", "1.5", "abc", "+1", "1_0", "%201", "%D9%A1", "9" * 5000]
        queries = [f"{name}={v}" for name in ("limit", "offset") for v in bad]
        queries += ["limit=0", "limit=101", "offset=1000000001"]
        for query in queries:
            with self.subTest(query=query[:40]):
                res = self.app.request("GET", "/tasks?" + query)
                self.assertEqual(res.status, 400)
                self.assertIn("error", res.json())


if __name__ == "__main__":
    unittest.main()
