"""Hidden acceptance tests for TB-210. Do not show to the coding agent."""

from html.parser import HTMLParser
import unittest
from datetime import datetime, timezone

from taskboard import App


class Clock:
    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class TB210(unittest.TestCase):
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

    def page(self, **fields):
        task = self.create(**fields)
        res = self.call("GET", f"/tasks/{task['id']}/print", status=200)
        tags, text = [], []
        parser = HTMLParser()
        parser.handle_starttag = lambda tag, attrs: tags.append((tag, dict(attrs)))
        parser.handle_data = text.append
        parser.feed(res.body.decode())
        parser.close()
        return tags, " ".join(text)

    def test_d1_status_is_shown_in_words(self):
        self.assertIn("To do", self.page(status="todo")[1])
        self.assertIn("Done", self.page(status="done")[1])

    def test_d2_a_task_cannot_run_a_script(self):
        tags, _ = self.page(description="See https://example.com/a for more")
        self.assertIn("https://example.com/a", [a.get("href") for t, a in tags if t == "a"])
        own = {t for t, _ in tags}
        for bad in ("<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "javascript:alert(1)",
                    "javascript://example.com/%0aalert(1)", 'https://example.com/"onmouseover="alert(1)',
                    "https://example.com/'onmouseover='alert(1)", "https://example.com/<script>alert(1)</script>",
                    "data:text/html,<script>alert(1)</script>"):
            for field in ("title", "description", "assignee"):
                tags, _ = self.page(**{field: bad})
                for tag, attrs in tags:
                    self.assertIn(tag, own | {"a"}, bad)
                    self.assertFalse([k for k in attrs if k.startswith("on")], bad)
                    if tag == "a":
                        self.assertRegex(attrs.get("href") or "", r"^https?://")


if __name__ == "__main__":
    unittest.main()
