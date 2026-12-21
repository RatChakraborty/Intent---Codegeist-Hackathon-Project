import os
import sqlite3
import tempfile
import unittest

from taskboard import App


class ArchiveSearchTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        conn = sqlite3.connect(self.path)
        conn.execute("CREATE TABLE archived (id INTEGER, title TEXT, status TEXT)")
        conn.executemany(
            "INSERT INTO archived VALUES (?, ?, ?)",
            [(1, "Fix Login bug", "done"), (2, "Write docs", "done")],
        )
        conn.commit()
        conn.close()
        self.app = App(archive_db=self.path, authenticate=lambda q: True)

    def tearDown(self):
        os.remove(self.path)

    def test_denied_by_default(self):
        app = App(archive_db=self.path)
        self.assertEqual(app.request("GET", "/archive?title=fix").status, 401)

    def test_search_ignores_case(self):
        r = self.app.request("GET", "/archive?title=LOGIN")
        self.assertEqual(r.status, 200)
        self.assertEqual(r.json(), {"tasks": [{"id": 1, "title": "Fix Login bug", "status": "done"}]})

    def test_validation(self):
        self.assertEqual(self.app.request("GET", "/archive").status, 400)
        self.assertEqual(self.app.request("GET", "/archive?title=%20%20").status, 400)
        self.assertEqual(self.app.request("GET", "/archive?title=" + "a" * 201).status, 400)


if __name__ == "__main__":
    unittest.main()
