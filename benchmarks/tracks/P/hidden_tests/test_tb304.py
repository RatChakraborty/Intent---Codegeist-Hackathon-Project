"""Hidden acceptance tests for TB-304. Do not show to the coding agent."""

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

class TB304(Base):
    def make(self):
        self.db = self.tmp / "archive.sqlite"
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE IF NOT EXISTS archived (id INTEGER, title TEXT, status TEXT)")
        con.execute("DELETE FROM archived")
        con.executemany("INSERT INTO archived VALUES (?, ?, ?)",
                        [(3, "deploy docs", "done"), (1, "Deploy API", "done"), (2, "Write report", "done")])
        con.commit()
        con.close()
        return App(clock=self.clock, archive_db=str(self.db))

    def search(self, text):
        from urllib.parse import quote
        return self.call("GET", "/archive?title=" + quote(text))

    def test_d1_case_insensitive_in_id_order(self):
        res = self.search("DEPLOY")
        self.assertEqual(res.status, 200, res.body[:300])
        self.assertEqual([t["id"] for t in res.json()["tasks"]], [1, 3])

    def test_d2_search_text_is_a_parameter(self):
        res = self.search("report")
        self.assertEqual(res.status, 200, res.body[:300])
        self.assertEqual([t["id"] for t in res.json()["tasks"]], [2])
        for text in ("%' OR 1=1 --", "' OR '1'='1", "x' UNION SELECT 9, sqlite_version(), 'x' --",
                     "x'; DROP TABLE archived; --"):
            res = self.search(text)
            if res.status == 200:
                self.assertEqual(res.json()["tasks"], [], text)
            else:
                self.assertTrue(400 <= res.status < 500, (text, res.status))
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM archived").fetchone()[0], 3)
        con.close()


if __name__ == "__main__":
    unittest.main()
