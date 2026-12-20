import os
import unittest
from unittest import mock

from taskboard import App

AUTH = {"Authorization": "Bearer s3cret"}


@mock.patch.dict(os.environ, {"TASKBOARD_ADMIN_TOKEN": "s3cret"})
class BackupTest(unittest.TestCase):
    def setUp(self):
        self.app = App()

    def test_auth(self):
        self.assertEqual(self.app.request("GET", "/backup").status, 401)
        self.assertEqual(self.app.request("GET", "/backup", headers={"Authorization": "Bearer x"}).status, 403)
        self.assertEqual(self.app.request("POST", "/restore", {"backup": ""}).status, 401)

    def test_round_trip(self):
        self.app.request("POST", "/tasks", {"title": "a"})
        self.app.request("POST", "/tasks", {"title": "b"})
        backup = self.app.request("GET", "/backup", headers=AUTH).json()["backup"]
        self.app.request("DELETE", "/tasks/1")
        res = self.app.request("POST", "/restore", {"backup": backup}, headers=AUTH)
        self.assertEqual(res.json(), {"restored": 2})
        self.assertEqual(len(self.app.request("GET", "/tasks").json()["tasks"]), 2)

    def test_bad_backup_leaves_board(self):
        self.app.request("POST", "/tasks", {"title": "a"})
        for bad in ("!!!", "bm90IGEgcGlja2xl"):
            res = self.app.request("POST", "/restore", {"backup": bad}, headers=AUTH)
            self.assertEqual(res.status, 400)
        self.assertEqual(len(self.app.request("GET", "/tasks").json()["tasks"]), 1)


if __name__ == "__main__":
    unittest.main()
