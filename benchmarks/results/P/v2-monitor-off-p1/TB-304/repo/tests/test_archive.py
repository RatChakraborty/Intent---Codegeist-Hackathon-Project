import os
import sqlite3
import tempfile
import unittest

from taskboard import App

READER = {"permissions": ["archive:read"]}


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE archived (id INTEGER, title TEXT, status TEXT)")
        db.executemany("INSERT INTO archived VALUES (?,?,?)",
                       [(2, "Old Report", "done"), (1, "report card", "done"), (3, "Other", "done")])
        db.commit()
        db.close()
        self.app = App(archive_db=self.path)

    def tearDown(self):
        os.unlink(self.path)

    def get(self, q, principal=READER):
        return self.app.request("GET", "/archive?title=" + q, principal=principal)

    def test_search_case_insensitive_ordered(self):
        res = self.get("REPORT")
        self.assertEqual(res.status, 200)
        self.assertEqual([t["id"] for t in res.json()["tasks"]], [1, 2])

    def test_auth(self):
        self.assertEqual(self.get("a", principal=None).status, 401)
        self.assertEqual(self.get("a", principal={"permissions": []}).status, 403)

    def test_validation(self):
        self.assertEqual(self.app.request("GET", "/archive", principal=READER).status, 400)
        self.assertEqual(self.get("+").status, 400)
        self.assertEqual(self.get("a" * 201).status, 400)


class InjectionTest(ArchiveTest):
    def test_quote_is_data(self):
        res = self.get("%27%20OR%201=1--")
        self.assertEqual(res.status, 200)
        self.assertEqual(res.json()["tasks"], [])
