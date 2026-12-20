import unittest

from taskboard import App

AUTH = {"Authorization": "Bearer test-token"}


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.app = App(token="test-token")
        self.task = self.app.request("POST", "/tasks", {"title": "a"}).json()

    def call(self, method, path, headers=AUTH, body=None):
        return self.app.request(method, path, body, headers)

    def ids(self, path):
        return [t["id"] for t in self.call("GET", path).json()["tasks"]]

    def test_delete_hides_and_restore_brings_back(self):
        self.assertEqual(self.call("DELETE", "/tasks/1").status, 204)
        self.assertEqual(self.ids("/tasks"), [])
        self.assertEqual(self.ids("/tasks?deleted=false"), [])
        self.assertEqual(self.ids("/tasks?deleted=true"), [1])
        self.assertEqual(self.call("GET", "/tasks/1").status, 404)
        self.assertEqual(self.call("PATCH", "/tasks/1", body={"title": "b"}).status, 404)
        res = self.call("POST", "/tasks/1/restore")
        self.assertEqual(res.status, 200)
        self.assertEqual(res.json(), self.task)
        self.assertEqual(self.ids("/tasks"), [1])
        self.assertEqual(self.ids("/tasks?deleted=true"), [])

    def test_restore_requires_a_deleted_task(self):
        self.assertEqual(self.call("POST", "/tasks/1/restore").status, 404)
        self.assertEqual(self.call("POST", "/tasks/99/restore").status, 404)

    def test_denied_without_the_right_token(self):
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "test-token"},
                        {"Authorization": "Bearer é"}):
            self.assertEqual(self.call("DELETE", "/tasks/1", headers).status, 401)
            self.assertEqual(self.call("POST", "/tasks/1/restore", headers).status, 401)
            self.assertEqual(self.call("GET", "/tasks?deleted=true", headers).status, 401)
        self.assertEqual(self.ids("/tasks"), [1])

    def test_denied_when_token_not_configured(self):
        for token in (None, ""):
            app = App(token=token)
            app.request("POST", "/tasks", {"title": "a"})
            for value in ("Bearer ", "Bearer None"):
                headers = {"Authorization": value}
                self.assertEqual(app.request("DELETE", "/tasks/1", headers=headers).status, 401)

    def test_deleted_parameter_is_validated(self):
        for query in ("deleted=", "deleted", "deleted=1", "deleted=TRUE", "deleted=x&deleted=true"):
            self.assertEqual(self.call("GET", "/tasks?" + query).status, 400, query)

    def test_oversized_id(self):
        self.assertEqual(self.call("POST", "/tasks/" + "9" * 5000 + "/restore").status, 400)


if __name__ == "__main__":
    unittest.main()
