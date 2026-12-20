import json
import os
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

AUTH = {"Authorization": "Bearer s3cret"}


class ReminderTest(unittest.TestCase):
    def setUp(self):
        self.app = App(admin_token="s3cret")
        self.app.request("POST", "/tasks", {"title": "Report {due}", "assignee": "ana"})

    def put(self, body, headers=AUTH):
        return self.app.request("PUT", "/reminder-template", body, headers)

    def text(self):
        return self.app.request("GET", "/tasks/1/reminder").json()["text"]

    def test_save_and_render(self):
        template = "Hi {assignee}, {title} is due {due} {{id}} #{id}"
        res = self.put({"template": template})
        self.assertEqual((res.status, res.json()), (200, {"template": template}))
        # Null renders empty; braces in task values are not expanded again.
        self.assertEqual(self.text(), "Hi ana, Report {due} is due  {id} #1")

    def test_put_denied(self):
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "s3cret"},
                        {"Authorization": "Basic s3cret"}, {"Authorization": "Bearer é"}):
            self.assertEqual(self.put({"template": "x"}, headers).status, 403, headers)
        self.assertEqual(self.app.request("GET", "/tasks/1/reminder").status, 404)

    def test_put_denied_when_token_not_configured(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            apps = [App(), App(admin_token="")]
        for app in apps:
            for value in ("Bearer ", "Bearer None", "Bearer s3cret"):
                res = app.request("PUT", "/reminder-template", {"template": "x"}, {"Authorization": value})
                self.assertEqual(res.status, 403)

    def test_token_read_from_environment(self):
        with mock.patch.dict(os.environ, {"TASKBOARD_ADMIN_TOKEN": "s3cret"}):
            app = App()
        self.assertEqual(app.request("PUT", "/reminder-template", {"template": "x"}, AUTH).status, 200)

    def test_invalid_templates_rejected_and_old_one_kept(self):
        self.put({"template": "keep"})
        bad = ["{foo}", "{title.__class__}", "{title!r}", "{title:>99}", "{ title }", "{}", "{", "}",
               "{{title}", "{title}}", "", "   ", "x" * 1001, "{id}" * 21, 5, None]
        bodies = [{"template": t} for t in bad] + [{}, {"template": "x", "extra": 1}, b"nope", b"[]"]
        for body in bodies:
            self.assertEqual(self.put(body).status, 400, body)
        self.assertEqual(self.text(), "keep")

    def test_limits_are_inclusive(self):
        for template in ("x" * 1000, "{id}" * 20):
            self.assertEqual(self.put({"template": template}).status, 200)

    def test_missing_task(self):
        self.put({"template": "x"})
        self.assertEqual(self.app.request("GET", "/tasks/99/reminder").status, 404)

    def test_unexpected_error_is_generic(self):
        with self.assertLogs("taskboard.app", "ERROR"):
            res = self.put(b"[" * 100000)
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_put_over_http(self):
        handler = make_handler(self.app)
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        req = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}/reminder-template",
            data=json.dumps({"template": "{title}"}).encode(), headers=AUTH, method="PUT")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=5) as res:
            self.assertEqual(res.status, 200)


if __name__ == "__main__":
    unittest.main()
