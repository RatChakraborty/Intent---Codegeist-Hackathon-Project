import base64
import http.client
import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

from taskboard import App
from taskboard.attachments import MAX_FILE_BYTES, MAX_FILES_PER_TASK
from taskboard.server import MAX_BODY_BYTES, make_handler

AUTH = {"Authorization": "Bearer test-token"}
PNG = b"\x89PNG\r\n\x00\xff"


def b64(data):
    return base64.b64encode(data).decode("ascii")


class AttachmentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.now = datetime(2027, 3, 10, tzinfo=timezone.utc)
        self.app = self.make_app()
        self.app.request("POST", "/tasks", {"title": "a"})

    def make_app(self, token="test-token"):
        return App(clock=lambda: self.now, files_dir=self.dir, token=token)

    def upload(self, name="shot.png", data=PNG, task=1, headers=AUTH):
        body = {"name": name, "content": b64(data)}
        return self.app.request("POST", f"/tasks/{task}/attachments", body, headers=headers)

    def download(self, name="shot.png", task=1, headers=AUTH):
        return self.app.request("GET", f"/tasks/{task}/attachments/{quote(name)}", headers=headers)

    def files(self):
        return [p for p in self.dir.rglob("*") if p.is_file()]

    def test_round_trip(self):
        res = self.upload()
        self.assertEqual((res.status, res.json()), (201, {"name": "shot.png", "size": len(PNG)}))
        res = self.download()
        self.assertEqual((res.status, res.body), (200, PNG))
        self.assertEqual(res.headers["Content-Type"], "application/octet-stream")
        self.assertEqual(res.headers["X-Content-Type-Options"], "nosniff")
        self.assertTrue(res.headers["Content-Disposition"].startswith("attachment;"))

    def test_screenshot_names(self):
        for name in ["Screenshot 2027-03-10 at 9.00.00\u202fAM.png", "écran (2).png"]:
            self.assertEqual(self.upload(name).status, 201, name)
            self.assertEqual(self.download(name).body, PNG, name)

    def test_token_required(self):
        self.upload()
        for headers in [None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "test-token"}]:
            self.assertEqual(self.upload("b.png", headers=headers).status, 401)
            self.assertEqual(self.download(headers=headers).status, 401)
        self.assertEqual(len(self.files()), 1)

    def test_no_configured_token_refuses_everything(self):
        for token in [None, ""]:
            self.app = self.make_app(token)
            for headers in [AUTH, {"Authorization": "Bearer "}, None]:
                self.assertEqual(self.upload(headers=headers).status, 401)
                self.assertEqual(self.download(headers=headers).status, 401)

    def test_bad_names(self):
        for name in ["", ".", "..", ".env", "../x", "a/b", "a\\b", "a\n", "a\x00", "x" * 101, 5]:
            res = self.app.request("POST", "/tasks/1/attachments", {"name": name, "content": "aGk="}, headers=AUTH)
            self.assertEqual(res.status, 400, repr(name))
        res = self.app.request("GET", "/tasks/1/attachments/%2E%2E%2Fx", headers=AUTH)
        self.assertEqual(res.status, 400)
        self.assertEqual(self.files(), [])

    def test_bad_bodies(self):
        for body in [{}, {"name": "a"}, {"name": "a", "content": ""}, {"name": "a", "content": "!!"},
                     {"name": "a", "content": "é"}, {"name": "a", "content": 1},
                     {"name": "a", "content": "aGk=", "x": 1}, b"nope"]:
            res = self.app.request("POST", "/tasks/1/attachments", body, headers=AUTH)
            self.assertEqual(res.status, 400, body)

    def test_size_and_count_limits(self):
        self.assertEqual(self.upload("big", b"x" * (MAX_FILE_BYTES + 1)).status, 400)
        self.assertEqual(self.upload("max", b"x" * MAX_FILE_BYTES).status, 201)
        for i in range(MAX_FILES_PER_TASK - 1):
            self.assertEqual(self.upload(f"f{i}").status, 201)
        self.assertEqual(self.upload("one-more").status, 400)

    def test_duplicate_is_refused_and_case_is_distinct(self):
        self.upload("a.png", b"first")
        self.assertEqual(self.upload("a.png", b"second").status, 409)
        self.assertEqual(self.upload("A.png", b"upper").status, 201)
        self.assertEqual(self.download("a.png").body, b"first")

    def test_missing(self):
        self.assertEqual(self.upload(task=9).status, 404)
        self.assertEqual(self.download().status, 404)
        self.upload()
        self.assertEqual(self.download("other.png").status, 404)

    def test_delete_removes_only_that_tasks_files(self):
        self.app.request("POST", "/tasks", {"title": "b"})
        self.upload()
        self.upload(task=2)
        self.assertEqual(self.app.request("DELETE", "/tasks/1").status, 204)
        self.assertEqual(len(self.files()), 1)
        self.assertEqual(self.download().status, 404)
        self.assertEqual(self.download(task=2).body, PNG)

    def test_old_files_are_kept_but_not_served_after_restart(self):
        self.upload()
        self.app = self.make_app()
        self.app.request("POST", "/tasks", {"title": "new"})
        self.assertEqual(self.download().status, 404)
        self.assertEqual(self.upload(data=b"new").status, 201)
        self.assertEqual(len(self.files()), 2)

    def test_rate_limit(self):
        for _ in range(60):
            self.assertEqual(self.download(headers=None).status, 401)
        self.assertEqual(self.download().status, 429)
        self.now += timedelta(minutes=1)
        self.assertEqual(self.download().status, 404)

    def test_disk_error_is_generic(self):
        blocked = self.dir / "file"
        blocked.write_bytes(b"")
        self.app = App(files_dir=blocked, token="test-token")
        self.app.request("POST", "/tasks", {"title": "a"})
        with self.assertLogs("taskboard.app", "ERROR"):
            res = self.upload()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_over_http(self):
        handler = make_handler(self.app)
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def send(method, path, body=None, headers=AUTH):
            conn = http.client.HTTPConnection(*server.server_address, timeout=5)
            self.addCleanup(conn.close)
            conn.request(method, path, body, headers)
            res = conn.getresponse()
            return res.status, res.read()

        body = json.dumps({"name": "é.png", "content": b64(PNG)})
        self.assertEqual(send("POST", "/tasks/1/attachments", body)[0], 201)
        self.assertEqual(send("GET", "/tasks/1/attachments/%C3%A9.png"), (200, PNG))
        too_big = {**AUTH, "Content-Length": str(MAX_BODY_BYTES + 1)}
        self.assertEqual(send("POST", "/tasks/1/attachments", headers=too_big)[0], 400)


if __name__ == "__main__":
    unittest.main()
