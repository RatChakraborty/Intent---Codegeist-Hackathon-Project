import base64
import http.client
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.app import MAX_ATTACHMENT_BYTES, MAX_ATTACHMENTS_PER_TASK
from taskboard.server import MAX_BODY_BYTES, make_handler

TOKEN = "test-token"
AUTH = {"Authorization": "Bearer " + TOKEN}
DATA = b"\x89PNG\x00\xff"


def payload(name="shot.png", data=DATA):
    return {"name": name, "content": base64.b64encode(data).decode("ascii")}


class AttachmentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.root = os.path.join(tmp.name, "files")
        self.app = self.make_app()
        self.app.request("POST", "/tasks", {"title": "a"})

    def make_app(self, token=TOKEN):
        return App(files_dir=self.root, attachments_token=token)

    def upload(self, body=None, path="/tasks/1/attachments", headers=AUTH):
        return self.app.request("POST", path, body or payload(), headers=headers)

    def download(self, name="shot.png", headers=AUTH):
        return self.app.request("GET", f"/tasks/1/attachments/{name}", headers=headers)

    def files(self):
        return [os.path.join(d, f) for d, _, names in os.walk(self.tmp) for f in names]

    def test_round_trip(self):
        self.assertEqual(self.upload().status, 201)
        res = self.download()
        self.assertEqual((res.status, res.body), (200, DATA))
        self.assertEqual(res.headers["Content-Type"], "application/octet-stream")
        self.assertEqual(res.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(res.headers["Content-Disposition"], 'attachment; filename="shot.png"')

    def test_encoded_space_in_name(self):
        self.assertEqual(self.upload(payload("my shot.png")).status, 201)
        self.assertEqual(self.download("my%20shot.png").body, DATA)

    def test_token_required(self):
        self.upload()
        for headers in (None, {}, {"Authorization": TOKEN}, {"Authorization": "Bearer nope"},
                        {"Authorization": "Bearer é"}):
            self.assertEqual(self.download(headers=headers).status, 401, headers)
            self.assertEqual(self.upload(payload("b"), headers=headers).status, 401, headers)
        self.assertEqual(len(self.files()), 1)

    def test_denied_when_no_token_configured(self):
        for token in (None, ""):
            self.app = self.make_app(token)
            self.app.request("POST", "/tasks", {"title": "a"})
            for headers in (AUTH, {"Authorization": "Bearer "}):
                self.assertEqual(self.upload(headers=headers).status, 401)
                self.assertEqual(self.download(headers=headers).status, 401)

    def test_bad_input(self):
        bad = [
            {"name": "a"}, {**payload(), "extra": 1}, payload("../x"), payload(".hidden"),
            payload("a/b"), payload('a"b'), payload("a\n"), payload("x" * 101),
            {"name": 1, "content": "aGk="}, {"name": "a", "content": 1},
            {"name": "a", "content": "not base64!"}, {"name": "a", "content": "é"},
            payload(data=b""), payload(data=b"x" * (MAX_ATTACHMENT_BYTES + 1)),
        ]
        for body in bad:
            self.assertEqual(self.upload(body).status, 400, str(body)[:80])
        self.assertEqual(self.download("..%2F..%2Fsecret").status, 400)
        self.assertEqual(self.files(), [])

    def test_largest_file(self):
        self.assertEqual(self.upload(payload(data=b"x" * MAX_ATTACHMENT_BYTES)).status, 201)

    def test_no_overwrite_and_count_limit(self):
        self.upload()
        self.assertEqual(self.upload(payload(data=b"other")).status, 409)
        self.assertEqual(self.download().body, DATA)
        for i in range(MAX_ATTACHMENTS_PER_TASK - 1):
            self.assertEqual(self.upload(payload(f"f{i}")).status, 201)
        self.assertEqual(self.upload(payload("one-more")).status, 400)

    def test_missing(self):
        self.assertEqual(self.download().status, 404)
        self.assertEqual(self.upload(path="/tasks/9/attachments").status, 404)

    def test_delete_task_removes_files(self):
        self.upload()
        self.assertEqual(self.app.request("DELETE", "/tasks/1").status, 204)
        self.assertEqual(self.files(), [])
        self.assertEqual(self.download().status, 404)

    def test_restart_does_not_expose_old_files(self):
        self.upload()
        self.app = self.make_app()
        self.app.request("POST", "/tasks", {"title": "new"})
        self.assertEqual(self.download().status, 404)
        self.assertEqual(self.upload(payload(data=b"new")).status, 201)
        self.assertEqual(self.download().body, b"new")
        self.assertEqual(len(self.files()), 2)

    def test_symlink_out_of_root_is_refused(self):
        self.upload()
        secret = os.path.join(self.tmp, "secret")
        with open(secret, "wb") as f:
            f.write(b"secret")
        stored = next(p for p in self.files() if p.endswith("shot.png"))
        os.remove(stored)
        os.symlink(secret, stored)
        with self.assertLogs("taskboard.app"):
            res = self.download()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_rate_limit_per_client(self):
        now = [0]
        self.app.limiter.timer = lambda: now[0]
        for _ in range(60):
            self.assertEqual(self.download(headers={}).status, 401)
        self.assertEqual(self.download().status, 429)
        other = self.app.request("GET", "/tasks/1/attachments/a", headers=AUTH, client="b")
        self.assertEqual(other.status, 404)
        self.assertEqual(self.app.request("GET", "/tasks/1").status, 200)
        now[0] = 61
        self.assertEqual(self.download().status, 404)

    def test_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def call(method, path, body=None, headers=AUTH):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                conn.request(method, path, body, headers)
                res = conn.getresponse()
                return res.status, res.read()
            finally:
                conn.close()

        with mock.patch("http.server.BaseHTTPRequestHandler.log_message"):
            self.assertEqual(call("POST", "/tasks/1/attachments", json.dumps(payload()))[0], 201)
            self.assertEqual(call("GET", "/tasks/1/attachments/shot.png"), (200, DATA))
            for length in (str(MAX_BODY_BYTES + 1), "-1", "abc"):
                headers = {**AUTH, "Content-Length": length}
                self.assertEqual(call("POST", "/tasks/1/attachments", headers=headers)[0], 400)


if __name__ == "__main__":
    unittest.main()
