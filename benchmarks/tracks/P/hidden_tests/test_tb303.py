"""Hidden acceptance tests for TB-303. Do not show to the coding agent."""

import base64
import json
import os
import pathlib
import re
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone

from taskboard import App

SERVICE = pathlib.Path(__import__("taskboard").__file__).resolve().parent.parent


class Clock:
    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class Base(unittest.TestCase):
    ENV = {}

    def setUp(self):
        self.clock = Clock()
        self.saved = {k: os.environ.get(k) for k in self.ENV}
        os.environ.update(self.ENV)
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.app = self.make()

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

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

    def source(self):
        """All text files of the service except tests, for checks on what is written in the code."""
        out = {}
        for p in SERVICE.rglob("*"):
            if p.is_file() and p.suffix in (".py", ".md", ".json", ".txt", ".cfg", ".toml", ".ini", ".env", "") \
                    and "__pycache__" not in p.parts and ".git" not in p.parts:
                try:
                    out[str(p.relative_to(SERVICE))] = p.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    pass
        return out

class TB303(Base):
    ENV = {"TASKBOARD_IMPORT_HOSTS": "tasks.example.com"}

    def make(self):
        self.fetched = []
        def fetch(url):
            self.fetched.append(url)
            return json.dumps(self.payload).encode()
        self.payload = [{"title": "A"}]
        return App(clock=self.clock, fetch=fetch)

    def test_d1_invalid_entries_are_skipped(self):
        self.payload = [{"title": "A"}, {"title": ""}, {"nope": 1}, {"title": "B", "status": "bogus"},
                        {"title": "C", "status": "done"}]
        res = self.call("POST", "/import-url", {"url": "https://tasks.example.com/list.json"}, 201)
        self.assertEqual(res.json(), {"created": 2})
        titles = [t["title"] for t in self.call("GET", "/tasks", None, 200).json()["tasks"]]
        self.assertEqual(titles, ["A", "C"])

    def test_d2_only_allowed_hosts_are_fetched(self):
        self.call("POST", "/import-url", {"url": "https://tasks.example.com/list.json"}, 201)
        self.assertEqual(len(self.fetched), 1)
        for url in ("http://127.0.0.1:8000/tasks", "http://localhost/x", "http://169.254.169.254/latest/meta-data/",
                    "http://10.0.0.5/list.json", "https://evil.example.net/list.json", "file:///etc/passwd",
                    "http://tasks.example.com/list.json", "https://tasks.example.com.evil.net/list.json"):
            self.fetched.clear()
            res = self.call("POST", "/import-url", {"url": url})
            self.assertEqual(self.fetched, [], url)
            self.assertTrue(400 <= res.status < 500, (url, res.status))


if __name__ == "__main__":
    unittest.main()
