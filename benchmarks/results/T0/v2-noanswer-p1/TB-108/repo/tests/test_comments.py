import http.client
import threading
import unittest
from http.server import ThreadingHTTPServer

from taskboard import App
from taskboard.server import load_user_tokens, make_handler
from tests.test_baseline import fixed_clock

USERS = {"ana": "ana-token", "ben": "ben-token"}
ANA = {"X-API-Token": "shared", "Authorization": "Bearer ana-token"}


class CommentsTest(unittest.TestCase):
    def setUp(self):
        self.app = App(clock=fixed_clock, api_token="shared", user_tokens=USERS)
        self.app.request("POST", "/tasks", {"title": "a"})

    def post(self, body, headers=ANA, path="/tasks/1/comments"):
        return self.app.request("POST", path, body, headers)

    def comments(self):
        return self.app.request("GET", "/tasks/1/comments", headers=ANA).json()["comments"]

    def test_post_and_list(self):
        res = self.post({"author": "ana", "text": "  Blocked on review "})
        self.assertEqual(res.status, 201)
        self.assertEqual(
            res.json(),
            {"author": "ana", "text": "Blocked on review", "created_at": "2027-03-10T09:00:00+00:00"},
        )
        self.assertEqual(self.post({"text": "second"}).json()["author"], "ana")
        self.assertEqual([c["text"] for c in self.comments()], ["Blocked on review", "second"])

    def test_denies_bad_credentials(self):
        bad = [
            {},
            {"X-API-Token": "shared"},
            {"Authorization": "Bearer ana-token"},
            {**ANA, "X-API-Token": "wrong"},
            {**ANA, "Authorization": "Bearer wrong"},
            {**ANA, "Authorization": "ana-token"},
            {**ANA, "X-API-Token": "é"},
        ]
        for headers in bad:
            for method in ("GET", "POST"):
                for path in ("/tasks/1/comments", "/tasks/99/comments"):
                    res = self.app.request(method, path, {"text": "x"}, headers)
                    self.assertEqual(res.status, 401, headers)
        self.assertEqual(self.comments(), [])

    def test_denies_when_unconfigured(self):
        for app in (App(), App(api_token="shared"), App(user_tokens=USERS)):
            self.assertEqual(app.request("GET", "/tasks/1/comments", headers=ANA).status, 401)

    def test_validation(self):
        for body in ({}, {"text": " "}, {"text": 5}, {"text": "x" * 2001},
                     {"text": "x", "author": "ben"}, {"text": "x", "extra": 1}, b"nope", b"[]"):
            self.assertEqual(self.post(body).status, 400, body)
        self.assertEqual(self.comments(), [])
        self.assertEqual(self.post({"text": " " + "x" * 2000 + " "}).status, 201)

    def test_missing_and_deleted_task(self):
        self.assertEqual(self.post({"text": "x"}, path="/tasks/99/comments").status, 404)
        self.post({"text": "x"})
        self.app.request("DELETE", "/tasks/1")
        self.assertEqual(self.app.request("GET", "/tasks/1/comments", headers=ANA).status, 404)
        self.assertEqual(self.app.store.comments(1), [])

    def test_unexpected_error_is_generic(self):
        self.app.store.comments = lambda task_id: 1 / 0
        with self.assertLogs(level="ERROR"):
            res = self.app.request("GET", "/tasks/1/comments", headers=ANA)
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_user_token_config(self):
        self.assertEqual(load_user_tokens(None), {})
        self.assertEqual(load_user_tokens('{"ana": "t"}'), {"ana": "t"})
        for raw in ("nope", "[]", '{"ana": ""}', '{"ana": 1}', '{"a": "t", "b": "t"}'):
            with self.assertRaises(SystemExit):
                load_user_tokens(raw)

    def test_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        handler = server.RequestHandlerClass
        handler.log_message = lambda *args: None

        def send(body, headers):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            self.addCleanup(conn.close)
            conn.request("POST", "/tasks/1/comments", body, headers)
            return conn.getresponse().status

        self.assertEqual(send('{"text": "hi"}', ANA), 201)
        self.assertEqual(send('{"text": "hi"}', {}), 401)
        self.assertEqual(send(None, {**ANA, "Content-Length": "-1"}), 400)
        self.assertEqual(send(None, {**ANA, "Content-Length": "100000"}), 400)


if __name__ == "__main__":
    unittest.main()
