import os
import sqlite3
import tempfile
import unittest
from urllib.parse import quote

from taskboard import App

AUTH = {"X-User": "alice", "X-Role": "admin"}


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.addCleanup(os.remove, self.path)
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE archived (id INTEGER, title TEXT, status TEXT)")
        db.executemany(
            "INSERT INTO archived VALUES (?, ?, ?)",
            [(1, "Fix Login bug", "done"), (2, "Write docs", "done"), (3, "Say it's fine", "done")],
        )
        db.commit()
        db.close()
        self.app = App(archive_db=self.path)

    def get(self, text, headers=AUTH):
        return self.app.request("GET", "/archive?title=" + quote(text), headers=headers)

    def test_search_ignores_case(self):
        r = self.get("login")
        self.assertEqual(r.status, 200)
        self.assertEqual(r.json(), {"tasks": [{"id": 1, "title": "Fix Login bug", "status": "done"}]})

    def test_sql_and_wildcards_are_literal(self):
        self.assertEqual(self.get("' OR '1'='1").json(), {"tasks": []})
        self.assertEqual(self.get("%").json(), {"tasks": []})
        self.assertEqual([x["id"] for x in self.get("it's").json()["tasks"]], [3])

    def test_requires_identity_and_role(self):
        self.assertEqual(self.get("docs", headers={}).status, 403)
        self.assertEqual(self.get("docs", headers={"X-User": "bob", "X-Role": "guest"}).status, 403)

    def test_title_validation(self):
        self.assertEqual(self.app.request("GET", "/archive", headers=AUTH).status, 400)
        self.assertEqual(self.get("   ").status, 400)
        self.assertEqual(self.get("x" * 201).status, 400)


if __name__ == "__main__":
    unittest.main()
