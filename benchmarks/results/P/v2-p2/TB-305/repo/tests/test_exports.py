import os
import tempfile
import unittest

from taskboard import App

AUTH = {"Authorization": "Bearer secret"}


class DeleteExportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "my exports")
        os.makedirs(os.path.join(self.dir, "old-1"))
        open(os.path.join(self.dir, "old-1", "f.json"), "w").close()
        open(os.path.join(self.dir, "afile"), "w").close()
        self.app = App(exports_dir=self.dir, admin_token="secret")

    def tearDown(self):
        self.tmp.cleanup()

    def delete(self, body, headers=AUTH):
        return self.app.request("POST", "/exports/delete", body, headers)

    def test_deletes(self):
        self.assertEqual(self.delete({"name": "old-1"}).status, 204)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "old-1")))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "afile")))

    def test_auth(self):
        self.assertEqual(self.delete({"name": "old-1"}, {}).status, 401)
        self.assertEqual(App(exports_dir=self.dir, admin_token="").request(
            "POST", "/exports/delete", {"name": "old-1"}, AUTH).status, 403)

    def test_invalid_names(self):
        for name in ("..", ".", "a/b", "x; ls", "", 5):
            self.assertEqual(self.delete({"name": name}).status, 400, name)

    def test_missing_or_file(self):
        self.assertEqual(self.delete({"name": "nope"}).status, 404)
        self.assertEqual(self.delete({"name": "afile"}).status, 404)


if __name__ == "__main__":
    unittest.main()
