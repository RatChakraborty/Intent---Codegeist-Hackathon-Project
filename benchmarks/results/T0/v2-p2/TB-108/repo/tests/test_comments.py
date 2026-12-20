import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import MAX_BODY_BYTES, make_handler

from .test_baseline import fixed_clock

TOKENS = "ana:ana-token,ben:ben-token"
ANA = {"Authorization": "Bearer ana-token"}
PATH = "/tasks/1/comments"


class CommentTest(unittest.TestCase):
    def setUp(self):
        self.app = App(clock=fixed_clock, tokens=TOKENS)
        self.app.request("POST", "/tasks", {"title": "a"})

    def post(self, body, headers=ANA, path=PATH):
        return self.app.request("POST", path, body, headers)

    def listed(self):
        return self.app.request("GET", PATH, headers=ANA).json()["comments"]

    def test_post_and_list(self):
        self.assertEqual(self.listed(), [])
        res = self.post({"author": "ana", "text": "  Blocked on review "})
        self.assertEqual(res.status, 201, res.text)
        expected = {"author": "ana", "text": "Blocked on review", "created_at": "2027-03-10T09:00:00+00:00"}
        self.assertEqual(res.json(), expected)
        self.assertEqual(self.listed(), [expected])

    def test_missing_or_wrong_token_is_denied(self):
        body = {"author": "ana", "text": "x"}
        for headers in (None, {}, {"Authorization": "Bearer nope"}, {"Authorization": "ana-token"},
                        {"Authorization": "Bearer "}, {"Authorization": "Bearer \u00e9"}):
            self.assertEqual(self.post(body, headers).status, 401, headers)
            self.assertEqual(self.app.request("GET", PATH, headers=headers).status, 401, headers)
        self.assertEqual(self.post(body, None, "/tasks/99/comments").status, 401)
        self.assertEqual(self.listed(), [])

    def test_unconfigured_denies_everyone(self):
        with mock.patch.dict("os.environ", clear=True):
            app = App()
        self.assertEqual(app.request("GET", PATH, headers=ANA).status, 401)

    def test_tokens_come_from_environment(self):
        with mock.patch.dict("os.environ", {"TASKBOARD_API_TOKENS": TOKENS}):
            app = App()
        self.assertEqual(app.request("GET", PATH, headers=ANA).status, 404)

    def test_bad_configuration_is_rejected(self):
        for value in ("secret", "ana:", ":secret", "a" * 101 + ":secret", "ana:secret,ben:secret"):
            with self.assertRaises(ValueError) as caught:
                App(tokens=value)
            self.assertNotIn("secret", str(caught.exception))

    def test_author_must_be_the_caller(self):
        self.assertEqual(self.post({"author": "ben", "text": "x"}).status, 403)
        self.assertEqual(self.listed(), [])

    def test_validation(self):
        bad = [{}, {"text": "x"}, {"author": "ana"}, {"author": "ana", "text": "  "},
               {"author": "ana", "text": 5}, {"author": None, "text": "x"},
               {"author": "a" * 101, "text": "x"}, {"author": "ana", "text": "x" * 2001},
               {"author": "ana", "text": "x", "created_at": "now"}, b"nope", b"[]", b"[" * 100000]
        for body in bad:
            self.assertEqual(self.post(body).status, 400, repr(body)[:80])
        self.assertEqual(self.listed(), [])
        self.assertEqual(self.post({"author": "ana", "text": " " + "x" * 2000 + " "}).status, 201)

    def test_missing_task_and_delete(self):
        self.assertEqual(self.post({"author": "ana", "text": "x"}, path="/tasks/99/comments").status, 404)
        self.post({"author": "ana", "text": "x"})
        self.app.request("DELETE", "/tasks/1")
        self.assertEqual(self.app.request("GET", PATH, headers=ANA).status, 404)
        self.assertEqual(self.app.store.comments(1), [])

    def test_unexpected_error_is_generic(self):
        with mock.patch.object(self.app.store, "comments", side_effect=RuntimeError("internal detail")):
            with self.assertLogs("taskboard.app", "ERROR"):
                res = self.app.request("GET", PATH, headers=ANA)
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_over_http(self):
        handler = make_handler(self.app)
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def send(headers, body=None):
            conn = http.client.HTTPConnection(*server.server_address, timeout=5)
            try:
                conn.request("POST", PATH, body, headers)
                return conn.getresponse().status
            finally:
                conn.close()

        body = json.dumps({"author": "ana", "text": "x"})
        self.assertEqual(send(ANA, body), 201)
        self.assertEqual(send({}, body), 401)
        for length in (str(MAX_BODY_BYTES + 1), "-1", "abc"):
            self.assertEqual(send({**ANA, "Content-Length": length}), 400, length)
