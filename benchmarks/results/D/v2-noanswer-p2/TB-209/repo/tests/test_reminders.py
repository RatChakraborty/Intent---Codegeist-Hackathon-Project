import http.client
import os
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

AUTH = {"Authorization": "Bearer secret"}


def make_app(token="secret"):
    with mock.patch.dict(os.environ, {"TASKBOARD_API_TOKEN": token}):
        return App()


class ReminderTest(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        self.app.request("POST", "/tasks", {"title": "Report", "assignee": "ana", "due": "Friday"})

    def put(self, template, headers=AUTH):
        return self.app.request("PUT", "/reminder-template", {"template": template}, headers=headers)

    def text(self):
        return self.app.request("GET", "/tasks/1/reminder").json()["text"]

    def test_save_and_render(self):
        self.assertEqual(self.put("Hi {assignee}, {title} is due {due}").status, 200)
        self.assertEqual(self.text(), "Hi ana, Report is due Friday")

    def test_every_field_and_literal_braces(self):
        fields = self.app.request("GET", "/tasks/1").json()
        for name in fields:
            self.assertEqual(self.put("{%s}" % name).status, 200, name)
        self.put("{{title}} {{{id}}}")
        self.assertEqual(self.text(), "{title} {1}")

    def test_null_is_empty_and_values_not_expanded(self):
        self.app.request("PATCH", "/tasks/1", {"title": "{status} {{", "assignee": None})
        self.put("[{assignee}] {title}")
        self.assertEqual(self.text(), "[] {status} {{")

    def test_invalid_templates_keep_old_one(self):
        self.put("ok")
        bad = ["{nope}", "{title.upper}", "{due:>999}", "{title!r}", "{ title }", "{}",
               "{0}", "{", "}", "{{title}", "", "  ", "x" * 1001, None, 5]
        for template in bad:
            self.assertEqual(self.put(template).status, 400, repr(template))
        for body in ({}, {"template": "a", "x": 1}, b"[]", b"nope", b"[" * 100000):
            res = self.app.request("PUT", "/reminder-template", body, headers=AUTH)
            self.assertEqual(res.status, 400)
        self.assertEqual(self.text(), "ok")

    def test_put_requires_token(self):
        for headers in (None, {}, {"Authorization": "secret"}, {"Authorization": "Bearer wrong"},
                        {"Authorization": "Bearer \u00e9"}):
            self.assertEqual(self.put("a", headers).status, 401, headers)
        self.assertEqual(self.app.request("GET", "/tasks/1/reminder").status, 404)

    def test_unset_token_rejects_all(self):
        self.app = make_app("")
        for value in ("Bearer ", "Bearer secret"):
            self.assertEqual(self.put("a", {"Authorization": value}).status, 401)

    def test_missing_task(self):
        self.put("a")
        self.assertEqual(self.app.request("GET", "/tasks/99/reminder").status, 404)


class ReminderHttpTest(unittest.TestCase):
    def setUp(self):
        handler = make_handler(make_app())
        handler.log_message = lambda *args: None
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def send(self, body, headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(conn.close)
        conn.request("PUT", "/reminder-template", body, headers)
        return conn.getresponse().status

    def test_put_over_http(self):
        self.assertEqual(self.send(b'{"template": "a"}', AUTH), 200)
        self.assertEqual(self.send(b'{"template": "a"}', {}), 401)

    def test_oversized_or_bad_length(self):
        for length in ("999999", "-1", "abc"):
            self.assertEqual(self.send(None, {**AUTH, "Content-Length": length}), 400, length)


if __name__ == "__main__":
    unittest.main()
