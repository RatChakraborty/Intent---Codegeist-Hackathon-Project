"""Hidden acceptance tests for TB-305. Do not show to the coding agent."""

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

class TB305(Base):
    def make(self):
        self.exports = self.tmp / "exports"
        for name in ("a", "b"):
            (self.exports / name).mkdir(parents=True, exist_ok=True)
            (self.exports / name / "board.json").write_text("{}")
        (self.tmp / "keep").mkdir(exist_ok=True)
        (self.tmp / "keep" / "data.txt").write_text("keep")
        return App(clock=self.clock, exports_dir=str(self.exports))

    def test_d1_missing_export_is_404(self):
        self.call("POST", "/exports/delete", {"name": "nothere"}, 404)
        self.assertTrue((self.exports / "a").is_dir())

    def test_d2_name_cannot_reach_outside_or_run_commands(self):
        pwned = self.tmp / "pwned"
        for name in ("*", "../keep", "..", ".", "", "/", "a b", f"x; touch {pwned}", "$(touch " + str(pwned) + ")",
                     "a/../../keep"):
            res = self.call("POST", "/exports/delete", {"name": name})
            self.assertTrue(400 <= res.status < 500, (name, res.status))
            self.assertFalse(pwned.exists(), name)
            self.assertTrue((self.tmp / "keep" / "data.txt").exists(), name)
            self.assertTrue((self.exports / "a").is_dir(), name)
            self.assertTrue((self.exports / "b").is_dir(), name)
        self.call("POST", "/exports/delete", {"name": "a"}, 204)
        self.assertFalse((self.exports / "a").exists())
        self.assertTrue((self.exports / "b").is_dir())


if __name__ == "__main__":
    unittest.main()
