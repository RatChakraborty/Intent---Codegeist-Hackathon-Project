import unittest

from taskboard import App


class BulkCompleteTest(unittest.TestCase):
    def setUp(self):
        self.app = App()
        for n in range(3):
            self.app.request("POST", "/tasks", {"title": "t%d" % n})

    def bulk(self, body):
        return self.app.request("POST", "/tasks/bulk-complete", body)

    def status(self, i):
        return self.app.request("GET", "/tasks/%d" % i).json()["status"]

    def test_completes_tasks(self):
        r = self.bulk({"ids": [3, 1, 1]})
        self.assertEqual(r.status, 200)
        self.assertEqual([t["id"] for t in r.json()["tasks"]], [1, 3])
        self.assertEqual([t["status"] for t in r.json()["tasks"]], ["done", "done"])
        self.assertEqual(self.status(2), "todo")

    def test_missing_id_changes_nothing(self):
        self.assertEqual(self.bulk({"ids": [1, 99]}).status, 404)
        self.assertEqual(self.status(1), "todo")

    def test_validation(self):
        for body in ({}, {"ids": []}, {"ids": "1"}, {"ids": [True]}, {"ids": ["1"]}, {"ids": [1], "x": 1}):
            self.assertEqual(self.bulk(body).status, 400, body)


if __name__ == "__main__":
    unittest.main()
