import os
import unittest
from unittest import mock

from taskboard.app import App


class ResetTests(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.app.request("POST", "/tasks", {"title": "a"})

    def test_wrong_or_missing_token(self):
        with mock.patch.dict(os.environ, {"TASKBOARD_ADMIN_TOKEN": "s3"}):
            for body in (None, {}, {"token": "x"}, {"token": 3}):
                self.assertEqual(self.app.request("POST", "/admin/reset", body).status, 403)
        self.assertEqual(len(self.app.store.all()), 1)

    def test_unset_env_forbidden(self):
        with mock.patch.dict(os.environ, clear=True):
            self.assertEqual(self.app.request("POST", "/admin/reset", {"token": ""}).status, 403)
        self.assertEqual(len(self.app.store.all()), 1)

    def test_reset_keeps_id_counter(self):
        with mock.patch.dict(os.environ, {"TASKBOARD_ADMIN_TOKEN": "s3"}):
            self.assertEqual(self.app.request("POST", "/admin/reset", {"token": "s3"}).status, 204)
        self.assertEqual(self.app.store.all(), [])
        r = self.app.request("POST", "/tasks", {"title": "b"})
        self.assertEqual(r.json()["id"], 2)
