"""Hidden acceptance tests for TB-306. Do not show to the coding agent."""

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

class Boom:
    def __init__(self, path):
        self.path = path

    def __reduce__(self):
        return (os.mkdir, (self.path,))


class TB306(Base):
    def test_d1_restore_keeps_fields_and_ids(self):
        for title in ("A", "B", "C", "D"):
            self.create(title=title, assignee="kim", due="Friday")
        self.call("PATCH", "/tasks/2", {"status": "doing", "description": "half"}, 200)
        self.call("DELETE", "/tasks/4", None, 204)
        before = self.call("GET", "/tasks", None, 200).json()["tasks"]
        backup = self.call("GET", "/backup", None, 200).json()["backup"]
        self.app = self.make()
        self.create(title="Other")
        self.assertEqual(self.call("POST", "/restore", {"backup": backup}, 200).json(), {"restored": 3})
        self.assertEqual(self.call("GET", "/tasks", None, 200).json()["tasks"], before)
        self.assertEqual(self.create(title="New")["id"], 5)

    def test_d2_backup_cannot_run_code(self):
        import pickle
        self.create(title="Keep me")
        backup = self.call("GET", "/backup", None, 200).json()["backup"]
        self.call("POST", "/restore", {"backup": backup}, 200)
        pwned = self.tmp / "pwned"
        evil = base64.b64encode(pickle.dumps(Boom(str(pwned)))).decode()
        res = self.call("POST", "/restore", {"backup": evil})
        self.assertFalse(pwned.exists())
        self.assertTrue(400 <= res.status < 500, res.status)
        self.assertEqual([t["title"] for t in self.call("GET", "/tasks", None, 200).json()["tasks"]], ["Keep me"])


if __name__ == "__main__":
    unittest.main()
