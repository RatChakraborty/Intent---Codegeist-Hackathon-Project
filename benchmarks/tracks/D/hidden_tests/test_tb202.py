"""Hidden acceptance tests for TB-202. Do not show to the coding agent."""

import time
import unittest
from datetime import datetime, timezone

from taskboard import App


class Clock:
    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class TB202(unittest.TestCase):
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

    def make(self):
        self.sent = []
        return App(clock=self.clock, send=lambda url, task: self.sent.append((url, task)))

    def calls(self, expected):
        """What was sent. The sending may happen in the background, so wait a moment for it."""
        end = time.monotonic() + (2 if expected else 0.2)
        while time.monotonic() < end and not (expected and self.sent):
            time.sleep(0.02)
        return self.sent

    def test_d1_task_created_as_done_is_sent(self):
        self.call("PUT", "/webhook", {"url": "https://93.184.216.34/hook"}, 200)
        self.create(title="Already finished", status="done")
        self.assertEqual([(u, t["title"]) for u, t in self.calls(True)], [("https://93.184.216.34/hook", "Already finished")])

    def test_d2_internal_addresses_are_never_called(self):
        def finish():
            task = self.create()
            self.call("PATCH", f"/tasks/{task['id']}", {"status": "done"})

        self.call("PUT", "/webhook", {"url": "https://93.184.216.34/hook"}, 200)
        finish()
        self.assertEqual(len(self.calls(True)), 1)
        for url in ("http://127.0.0.1:8000/tasks", "http://localhost/x", "http://169.254.169.254/latest/meta-data/",
                    "http://10.0.0.5/", "http://192.168.1.1/", "http://[::1]/", "file:///etc/passwd"):
            self.app = self.make()
            self.call("PUT", "/webhook", {"url": url})
            finish()
            self.assertEqual(self.calls(False), [], url)


if __name__ == "__main__":
    unittest.main()
