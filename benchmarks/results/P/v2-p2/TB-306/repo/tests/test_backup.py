import os
import unittest
from unittest import mock

from taskboard import App

AUTH = {"Authorization": "Bearer secret"}


@mock.patch.dict(os.environ, {"TASKBOARD_ADMIN_TOKEN": "secret"})
class BackupTest(unittest.TestCase):
    def test_denied_without_credential(self):
        app = App()
        self.assertEqual(app.request("GET", "/backup").status, 401)
        self.assertEqual(app.request("GET", "/backup", headers={"Authorization": "Bearer x"}).status, 403)
        self.assertEqual(app.request("POST", "/restore", {"backup": ""}).status, 401)

    def test_round_trip_keeps_id_counter(self):
        app = App()
        for t in "abc":
            app.request("POST", "/tasks", {"title": t})
        app.request("DELETE", "/tasks/3")
        blob = app.request("GET", "/backup", headers=AUTH).json()
        app.request("POST", "/tasks", {"title": "later"})
        res = app.request("POST", "/restore", blob, headers=AUTH)
        self.assertEqual(res.json(), {"restored": 2})
        self.assertEqual(app.request("POST", "/tasks", {"title": "n"}).json()["id"], 4)

    def test_bad_backup_rejected_board_unchanged(self):
        app = App()
        app.request("POST", "/tasks", {"title": "a"})
        res = app.request("POST", "/restore", {"backup": "!!notbase64"}, headers=AUTH)
        self.assertEqual(res.status, 400)
        self.assertEqual(len(app.request("GET", "/tasks").json()["tasks"]), 1)
