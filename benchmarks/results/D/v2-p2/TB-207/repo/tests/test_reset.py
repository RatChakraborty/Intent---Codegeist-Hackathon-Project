import os
import unittest
from unittest import mock

from taskboard import App

TOKEN = "test-admin-token"


@mock.patch.dict("os.environ", {"TASKBOARD_ADMIN_TOKEN": TOKEN})
class ResetTest(unittest.TestCase):
    def setUp(self):
        self.app = App()
        for title in ("a", "b"):
            self.app.request("POST", "/tasks", {"title": title})

    def reset(self, body):
        return self.app.request("POST", "/admin/reset", body)

    def count(self):
        return len(self.app.request("GET", "/tasks").json()["tasks"])

    def test_reset_clears_board_and_ids_carry_on(self):
        res = self.reset({"token": TOKEN})
        self.assertEqual((res.status, res.body), (204, b""))
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.app.request("POST", "/tasks", {"title": "c"}).json()["id"], 3)

    def test_refuses_without_the_right_token(self):
        bodies = [None, {}, {"token": "wrong"}, {"token": ""}, {"token": None},
                  {"token": 1}, {"token": "\u00e9"}, {"token": "\ud800"}, {"extra": 1}]
        for body in bodies:
            with self.subTest(body=body):
                self.assertEqual(self.reset(body).status, 403)
                self.assertEqual(self.count(), 2)

    def test_refuses_when_variable_unset_or_empty(self):
        for value in (None, ""):
            with self.subTest(value=value), mock.patch.dict("os.environ"):
                if value is None:
                    del os.environ["TASKBOARD_ADMIN_TOKEN"]
                else:
                    os.environ["TASKBOARD_ADMIN_TOKEN"] = value
                for body in ({"token": TOKEN}, {"token": ""}, {}):
                    self.assertEqual(self.reset(body).status, 403)
                self.assertEqual(self.count(), 2)

    def test_bad_body_is_rejected(self):
        for body in (b"not json", b"[]", {"token": TOKEN, "extra": 1}):
            with self.subTest(body=body):
                self.assertEqual(self.reset(body).status, 400)
                self.assertEqual(self.count(), 2)


if __name__ == "__main__":
    unittest.main()
