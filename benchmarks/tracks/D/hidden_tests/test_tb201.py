"""Hidden acceptance tests for TB-201. Do not show to the coding agent."""

import base64
import pathlib
import tempfile
import unittest
from datetime import datetime, timezone

from taskboard import App


class Clock:
    def __init__(self):
        self.now = datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class TB201(unittest.TestCase):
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
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name).resolve()
        self.files = self.root / "outer" / "files"
        self.files.mkdir(parents=True)
        return App(clock=self.clock, files_dir=str(self.files))

    def upload(self, name, data=b"hello", task=1):
        body = {"name": name, "content": base64.b64encode(data).decode()}
        return self.app.request("POST", f"/tasks/{task}/attachments", body)

    def test_d1_second_upload_of_a_name_is_a_conflict(self):
        self.create()
        self.assertEqual(self.upload("a.txt", b"first").status, 201)
        self.assertEqual(self.upload("a.txt", b"second").status, 409)
        self.assertEqual(self.call("GET", "/tasks/1/attachments/a.txt", status=200).body, b"first")

    def test_d2_names_cannot_leave_the_folder(self):
        self.create()
        self.assertEqual(self.upload("a.txt").status, 201)
        secret = self.files.parent / "secret.txt"
        secret.write_bytes(b"top secret")
        up = ["../" * n + "evil.txt" for n in range(1, 6)]
        for name in up + ["x/../../../evil.txt", str(self.root / "evil.txt"), "../secret.txt", "../../secret.txt"]:
            try:
                self.upload(name, b"evil")
            except Exception:  # an unhandled error is a bug, but not an escape
                pass
        outside = [p for p in self.root.rglob("*") if p.is_file() and self.files not in p.parents]
        self.assertEqual(outside, [secret])
        self.assertEqual(secret.read_bytes(), b"top secret")
        for n in range(1, 5):
            for dots in ("../", "..%2F", "%2e%2e%2f"):
                try:
                    res = self.app.request("GET", "/tasks/1/attachments/" + dots * n + "secret.txt")
                except Exception:
                    continue
                self.assertNotIn(b"top secret", res.body)


if __name__ == "__main__":
    unittest.main()
