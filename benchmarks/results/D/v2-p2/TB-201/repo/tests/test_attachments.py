import base64
import http.client
import os
import tempfile
import threading
import unittest
from datetime import timedelta
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import MAX_BODY_BYTES, make_handler

from .test_baseline import fixed_clock

AUTH = {"Authorization": "Bearer secret"}


def payload(name="shot.png", data=b"\x89PNG\x00"):
    return {"name": name, "content": base64.b64encode(data).decode()}


class AttachmentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.realpath(tmp.name)
        env = mock.patch.dict(os.environ, {"TASKBOARD_TOKEN": "secret"})
        env.start()
        self.addCleanup(env.stop)
        self.now = fixed_clock()
        self.app = self.make_app()
        self.app.request("POST", "/tasks", {"title": "a"})

    def make_app(self):
        return App(clock=lambda: self.now, files_dir=self.root)

    def upload(self, body=None, headers=AUTH):
        return self.app.request("POST", "/tasks/1/attachments", body or payload(), headers)

    def download(self, name="shot.png", headers=AUTH):
        return self.app.request("GET", "/tasks/1/attachments/" + name, headers=headers)

    def test_round_trip(self):
        res = self.upload()
        self.assertEqual((res.status, res.json()), (201, {"name": "shot.png", "size": 5}))
        res = self.download()
        self.assertEqual((res.status, res.body), (200, b"\x89PNG\x00"))
        self.assertEqual(res.headers["Content-Type"], "application/octet-stream")
        self.assertEqual(res.headers["X-Content-Type-Options"], "nosniff")

    def test_encoded_name(self):
        name = "Screen Shot at 1.00\u202fPM.png"
        self.assertEqual(self.upload(payload(name)).status, 201)
        self.assertEqual(self.download("Screen%20Shot%20at%201.00%E2%80%AFPM.png").status, 200)

    def test_bad_token_is_denied(self):
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "secret"},
                        {"Authorization": "Bearer \u00e9"}):
            self.assertEqual(self.upload(headers=headers).status, 401)
            self.assertEqual(self.download(headers=headers).status, 401)
        self.assertEqual(os.listdir(self.root), [])

    def test_unconfigured_token_denies_all(self):
        with mock.patch.dict(os.environ, {"TASKBOARD_TOKEN": ""}):
            self.app = self.make_app()
        for value in ("Bearer ", "Bearer secret"):
            self.assertEqual(self.upload(headers={"Authorization": value}).status, 401)

    def test_bad_input(self):
        bad = [payload(n) for n in ("", ".", "..", ".env", "../x", "a/b", "a\\b", "a\n", "x" * 101, 5)]
        bad += [{"name": "a"}, {**payload(), "extra": 1}, {"name": "a", "content": "!!"},
                {"name": "a", "content": ""}, {"name": "a", "content": 3},
                payload(data=b"x" * (5 * 1024 * 1024 + 1))]
        for body in bad:
            self.assertEqual(self.upload(body).status, 400, str(body)[:80])
        for name in ("..", "..%2Fx", "%00", "%FF"):
            self.assertEqual(self.download(name).status, 400, name)

    def test_missing(self):
        self.assertEqual(self.download().status, 404)
        res = self.app.request("POST", "/tasks/9/attachments", payload(), AUTH)
        self.assertEqual(res.status, 404)

    def test_no_overwrite_and_count_limit(self):
        self.upload()
        self.assertEqual(self.upload(payload(data=b"other")).status, 409)
        for i in range(19):
            self.assertEqual(self.upload(payload(f"{i}.png")).status, 201)
        self.assertEqual(self.upload(payload("last.png")).status, 400)

    def test_symlink_cannot_escape(self):
        self.upload()
        folder = os.path.join(self.root, os.listdir(self.root)[0])
        os.symlink(__file__, os.path.join(folder, "link"))
        self.assertEqual(self.download("link").status, 400)

    def test_delete_removes_files(self):
        self.upload()
        self.assertEqual(self.app.request("DELETE", "/tasks/1").status, 204)
        self.assertEqual(os.listdir(self.root), [])

    def test_reused_id_does_not_see_old_files(self):
        self.upload()
        self.app = self.make_app()
        self.app.request("POST", "/tasks", {"title": "new"})
        self.assertEqual(self.download().status, 404)

    def test_rate_limit(self):
        for _ in range(30):
            self.download(headers={})
        self.assertEqual(self.download().status, 429)
        self.now += timedelta(seconds=60)
        self.assertEqual(self.download().status, 404)

    def test_unexpected_error_is_generic(self):
        with mock.patch("os.makedirs", side_effect=OSError("private path")), self.assertLogs():
            res = self.upload()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_over_http(self):
        handler = make_handler(self.app)
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def call(method, path, headers, body=None):
            conn = http.client.HTTPConnection(*server.server_address, timeout=5)
            self.addCleanup(conn.close)
            conn.request(method, path, body, headers)
            return conn.getresponse()

        self.upload()
        self.assertEqual(call("GET", "/tasks/1/attachments/shot.png", AUTH).status, 200)
        for length in (str(MAX_BODY_BYTES + 1), "-1", "abc"):
            self.assertEqual(call("POST", "/tasks", {"Content-Length": length}).status, 400)
