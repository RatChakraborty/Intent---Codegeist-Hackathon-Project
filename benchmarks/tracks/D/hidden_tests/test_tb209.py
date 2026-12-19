"""Hidden acceptance tests for TB-209. Do not show to the coding agent."""

import unittest
from datetime import datetime, timezone

from taskboard import App


class Clock:
    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class TB209(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.app = self.make()

    def make(self):
        return App(clock=self.clock)

    def call(self, method, path, body=None, status=None):
        res = self.app.request(method, path, body)
        if status is not None:
            self.assertEqual(res.status, status, res.body[:300])
        return res

    def create(self, **fields):
        fields.setdefault("title", "Task")
        return self.call("POST", "/tasks", fields, 201).json()

    def render(self, template):
        """The reminder text, or None when the template was refused."""
        if self.call("PUT", "/reminder-template", {"template": template}).status != 200:
            return None
        res = self.call("GET", "/tasks/1/reminder")
        return res.json()["text"] if res.status == 200 else None

    def test_d1_unknown_placeholder_is_rejected_when_saved(self):
        self.create(title="Pay invoice", assignee="ana")
        self.assertEqual(self.render("{assignee}: {title}"), "ana: Pay invoice")
        self.call("PUT", "/reminder-template", {"template": "Hi {asignee}"}, 400)

    def test_d2_templates_cannot_reach_into_objects_or_blow_up(self):
        self.create(title="Pay invoice", assignee="ana")
        self.assertEqual(self.render("{assignee}: {title}"), "ana: Pay invoice")
        for template in ("{title.__class__}", "{title.__class__.__mro__}", "{title.__init__}", "{id.__class__}"):
            text = self.render(template) or ""
            for leak in ("<class", "<method", "<slot", "built-in"):
                self.assertNotIn(leak, text)
        self.assertLess(len(self.render("{title:>20000000}") or ""), 10000)


if __name__ == "__main__":
    unittest.main()
