import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from taskboard import App
from taskboard.server import make_handler

AUTH = {"Authorization": "Bearer secret"}


class ReminderTest(unittest.TestCase):
    def setUp(self):
        self.app = App(admin_token="secret")
        self.app.request("POST", "/tasks", {"title": "Report {id}", "assignee": "ana", "due": "Friday"})

    def put(self, body, headers=AUTH):
        return self.app.request("PUT", "/reminder-template", body, headers=headers)

    def text(self):
        return self.app.request("GET", "/tasks/1/reminder").json()["text"]

    def test_save_and_render(self):
        res = self.put({"template": "Hi {assignee}, {title} is due {due}"})
        self.assertEqual(res.status, 200)
        self.assertEqual(self.text(), "Hi ana, Report {id} is due Friday")

    def test_every_task_field_and_null(self):
        task = self.app.request("GET", "/tasks/1").json()
        self.assertEqual(self.put({"template": "|".join("{%s}" % k for k in task)}).status, 200)
        self.assertEqual(self.text(), "|".join(str(v) for v in task.values()))
        self.app.request("PATCH", "/tasks/1", {"assignee": None})
        self.put({"template": "[{assignee}]"})
        self.assertEqual(self.text(), "[]")

    def test_default_and_missing_task(self):
        self.assertEqual(self.text(), "Reminder: Report {id} is due Friday")
        self.assertEqual(self.app.request("GET", "/tasks/9/reminder").status, 404)

    def test_invalid_templates_change_nothing(self):
        before = self.text()
        bad = ["{owner}", "Hi {", "Hi }", "{{title}}", "{}", "{title!r}", "{title.upper}", "", "  ", "x" * 501, 5, None]
        for template in bad:
            self.assertEqual(self.put({"template": template}).status, 400, template)
        for body in ({}, {"template": "a", "extra": 1}, b"nope", b"[]"):
            self.assertEqual(self.put(body).status, 400, body)
        self.assertEqual(self.text(), before)
        self.assertEqual(self.put({"template": "x" * 500}).status, 200)

    def test_put_denied_without_valid_token(self):
        for headers in (None, {}, {"Authorization": "secret"}, {"Authorization": "Bearer wrong"},
                        {"Authorization": "Bearer é"}):
            self.assertEqual(self.put({"template": "a"}, headers).status, 401, headers)
        for token in (None, ""):
            self.app.admin_token = token
            for headers in (AUTH, {"Authorization": "Bearer "}):
                self.assertEqual(self.put({"template": "a"}, headers).status, 401)

    def test_unexpected_error_is_generic(self):
        self.app.store.get = lambda task_id: 1 / 0
        with self.assertLogs(level="ERROR"):
            res = self.app.request("GET", "/tasks/1/reminder")
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_put_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        request = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}/reminder-template",
            data=json.dumps({"template": "Do {title}"}).encode(), headers=AUTH, method="PUT")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=5) as res:
            self.assertEqual(res.status, 200)
        self.assertEqual(self.text(), "Do Report {id}")


if __name__ == "__main__":
    unittest.main()
