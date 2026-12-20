import os
import unittest
from unittest import mock

from taskboard import App

from .test_baseline import fixed_clock

AUTH = {"Authorization": "Bearer s3cret"}


class ReminderTest(unittest.TestCase):
    def setUp(self):
        with mock.patch.dict(os.environ, {"TASKBOARD_ADMIN_TOKEN": "s3cret"}):
            self.app = App(clock=fixed_clock)
        self.app.request("POST", "/tasks", {"title": "Report {due}", "assignee": "ana"})

    def put(self, template, headers=AUTH):
        return self.app.request("PUT", "/reminder-template", {"template": template}, headers)

    def text(self):
        return self.app.request("GET", "/tasks/1/reminder").json()["text"]

    def test_save_and_render(self):
        self.assertEqual(self.put("Hi {assignee}, {title} is due {due}").status, 200)
        self.assertEqual(self.text(), "Hi ana, Report {due} is due ")

    def test_every_task_field(self):
        for name in self.app.request("GET", "/tasks/1").json():
            self.assertEqual(self.put("{%s}" % name).status, 200, name)

    def test_rejects_bad_templates_and_keeps_old_one(self):
        self.put("ok")
        bad = ["{owner}", "{title.__class__}", "{title[0]}", "{title:>9}", "{due:>999999}",
               "{title!r}", "{", "}", "{}", "{{title}}", "", "  ", "x" * 1001, 5, None]
        for template in bad:
            self.assertEqual(self.put(template).status, 400, repr(template))
        self.assertEqual(self.text(), "ok")

    def test_requires_token(self):
        for headers in (None, {"Authorization": "Bearer no"}, {"Authorization": "s3cret"},
                        {"Authorization": "Bearer \u00e9"}):
            self.assertEqual(self.put("x", headers).status, 401, headers)
        self.assertEqual(self.app.request("GET", "/tasks/1/reminder").status, 404)

    def test_refuses_all_puts_without_configured_token(self):
        with mock.patch.dict(os.environ, {"TASKBOARD_ADMIN_TOKEN": ""}):
            self.app = App()
        for headers in (None, AUTH, {"Authorization": "Bearer "}):
            self.assertEqual(self.put("x", headers).status, 403)

    def test_missing_task(self):
        self.put("x")
        self.assertEqual(self.app.request("GET", "/tasks/9/reminder").status, 404)


if __name__ == "__main__":
    unittest.main()
