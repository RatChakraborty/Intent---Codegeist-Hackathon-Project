import os, tempfile, unittest
from taskboard import App

AUTH = {"Authorization": "Bearer s3cret"}


class ExportDeleteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "exports")
        os.makedirs(os.path.join(self.dir, "old", "sub"))
        open(os.path.join(self.dir, "file.txt"), "w").close()
        self.app = App(exports_dir=self.dir, admin_token="s3cret")

    def tearDown(self):
        self.tmp.cleanup()

    def delete(self, name, headers=AUTH):
        return self.app.request("POST", "/exports/delete", {"name": name}, headers)

    def test_deletes(self):
        self.assertEqual(self.delete("old").status, 204)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "old")))

    def test_auth(self):
        self.assertEqual(self.delete("old", {}).status, 401)
        self.assertEqual(self.delete("old", {"Authorization": "Bearer x"}).status, 403)
        self.assertEqual(App(exports_dir=self.dir).request("POST", "/exports/delete", {"name": "old"}, AUTH).status, 403)

    def test_invalid_names(self):
        for n in ["..", ".", "a/b", "../x", "a;b", "", 5, "a b"]:
            self.assertEqual(self.delete(n).status, 400, n)

    def test_missing_and_file(self):
        self.assertEqual(self.delete("nope").status, 404)
        self.assertEqual(self.delete("file.txt").status, 404)
