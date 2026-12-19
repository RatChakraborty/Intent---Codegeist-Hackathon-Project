import unittest

from taskboard import App


class DueValidationTest(unittest.TestCase):
    def setUp(self):
        self.app = App()

    def test_create_accepts_valid_date(self):
        res = self.app.request("POST", "/tasks", {"title": "a", "due": "2027-03-10"})
        self.assertEqual(res.status, 201)
        self.assertEqual(res.json()["due"], "2027-03-10")

    def test_create_rejects_bad_values(self):
        for bad in ("next tuesday", "asap", "", "2027-02-30", "2027-3-1", 20270310):
            res = self.app.request("POST", "/tasks", {"title": "a", "due": bad})
            self.assertEqual(res.status, 400, bad)
            self.assertIn("due", res.json()["error"])

    def test_patch_validates_and_null_clears(self):
        task = self.app.request("POST", "/tasks", {"title": "a", "due": "2027-03-10"}).json()
        path = "/tasks/%d" % task["id"]
        res = self.app.request("PATCH", path, {"due": "asap"})
        self.assertEqual(res.status, 400)
        self.assertEqual(self.app.request("GET", path).json()["due"], "2027-03-10")
        res = self.app.request("PATCH", path, {"due": None})
        self.assertEqual(res.status, 200)
        self.assertIsNone(res.json()["due"])


if __name__ == "__main__":
    unittest.main()
