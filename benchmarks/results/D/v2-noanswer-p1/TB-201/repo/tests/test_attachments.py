import base64
import http.client
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

from taskboard import App
from taskboard.attachments import MAX_FILE_BYTES
from taskboard.server import MAX_BODY_BYTES, make_handler

AUTH = {"Authorization": "Bearer s3cret"}


def encode(data):
    return base64.b64encode(data).decode("ascii")


class AttachmentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.join(tmp.name, "files")
        self.now = 0.0
        self.app = self.make_app()
        self.app.request("POST", "/tasks", {"title": "a"})

    def make_app(self, token="s3cret"):
        return App(files_dir=self.dir, token=token, timer=lambda: self.now)

    def upload(self, name="shot.png", data=b"\x89PNG\x00", task=1, headers=AUTH):
        body = {"name": name, "content": encode(data)}
        return self.app.request("POST", f"/tasks/{task}/attachments", body, headers=headers)

    def download(self, name="shot.png", task=1, headers=AUTH):
        return self.app.request("GET", f"/tasks/{task}/attachments/{name}", headers=headers)

    def test_round_trip_is_a_download(self):
        res = self.upload()
        self.assertEqual((res.status, res.json()), (201, {"name": "shot.png", "size": 5}))
        res = self.download()
        self.assertEqual((res.status, res.body), (200, b"\x89PNG\x00"))
        self.assertEqual(res.headers["Content-Type"], "application/octet-stream")
        self.assertEqual(res.headers["X-Content-Type-Options"], "nosniff")
        self.assertTrue(res.headers["Content-Disposition"].startswith("attachment;"))

    def test_percent_encoded_name(self):
        self.assertEqual(self.upload(name="my shot é.png").status, 201)
        self.assertEqual(self.download("my%20shot%20%C3%A9.png").status, 200)

    def test_token_required(self):
        self.upload()
        for headers in (None, {}, {"Authorization": "Bearer no"}, {"Authorization": "s3cret"}):
            self.assertEqual(self.upload("b", headers=headers).status, 401)
            self.assertEqual(self.download(headers=headers).status, 401)

    def test_no_configured_token_denies_all(self):
        for token in (None, ""):
            self.app = self.make_app(token)
            self.app.request("POST", "/tasks", {"title": "a"})
            for headers in (AUTH, {"Authorization": "Bearer "}, None):
                self.assertEqual(self.upload(headers=headers).status, 401)

    def test_bad_names(self):
        for name in ("", ".", "..", ".env", "../x", "a/b", "a\\b", "a\x00b", "a\nb", "x" * 101, 5):
            self.assertEqual(self.upload(name=name).status, 400, repr(name))
        for name in ("..", "%2e%2e", "..%2Fx", "%00", "%ff"):
            self.assertEqual(self.download(name).status, 400, name)

    def test_bad_bodies(self):
        for body in ({}, {"name": "a"}, {"name": "a", "content": "!!"}, {"name": "a", "content": ""},
                     {"name": "a", "content": 1}, {"name": "a", "content": "YQ==", "x": 1}, b"nope"):
            res = self.app.request("POST", "/tasks/1/attachments", body, headers=AUTH)
            self.assertEqual(res.status, 400, repr(body))

    def test_limits(self):
        self.assertEqual(self.upload("big", b"x" * (MAX_FILE_BYTES + 1)).status, 400)
        self.assertEqual(self.upload("max", b"x" * MAX_FILE_BYTES).status, 201)
        for i in range(9):
            self.assertEqual(self.upload(f"f{i}").status, 201)
        self.assertEqual(self.upload("eleventh").status, 400)

    def test_no_overwrite(self):
        self.upload(data=b"first")
        self.assertEqual(self.upload(data=b"second").status, 409)
        self.assertEqual(self.download().body, b"first")

    def test_missing(self):
        self.assertEqual(self.download().status, 404)
        self.assertEqual(self.upload(task=9).status, 404)
        self.assertEqual(self.download(task=9).status, 404)

    def test_symlink_out_of_folder_is_refused(self):
        self.upload()
        outside = os.path.join(os.path.dirname(self.dir), "secret")
        with open(outside, "w") as f:
            f.write("secret")
        os.symlink(outside, os.path.join(self.dir, "1", "link"))
        with self.assertLogs("taskboard.app"):
            res = self.download("link")
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_delete_removes_files(self):
        self.upload()
        self.assertEqual(self.app.request("DELETE", "/tasks/1").status, 204)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "1")))

    def test_restart_does_not_expose_leftovers(self):
        self.upload()
        self.app = self.make_app()
        self.app.request("POST", "/tasks", {"title": "new"})
        self.assertEqual(self.download().status, 404)

    def test_failed_tokens_are_rate_limited(self):
        for _ in range(10):
            self.assertEqual(self.download(headers=None).status, 401)
        self.assertEqual(self.download().status, 429)
        self.now = 61
        self.assertEqual(self.download().status, 404)

    def test_requests_are_rate_limited(self):
        for _ in range(60):
            self.download()
        self.assertEqual(self.upload().status, 429)
        self.now = 61
        self.assertEqual(self.upload().status, 201)


class ServerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        handler = make_handler(App(files_dir=tmp.name, token="s3cret"))
        handler.log_message = lambda *args: None
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def send(self, method, path, body=None, headers={}):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        self.addCleanup(conn.close)
        conn.request(method, path, body, headers)
        res = conn.getresponse()
        return res.status, res.read()

    def test_headers_reach_the_app(self):
        self.send("POST", "/tasks", '{"title": "a"}')
        body = '{"name": "a.txt", "content": "aGk="}'
        self.assertEqual(self.send("POST", "/tasks/1/attachments", body, AUTH)[0], 201)
        self.assertEqual(self.send("GET", "/tasks/1/attachments/a.txt", headers=AUTH), (200, b"hi"))

    def test_bad_content_length_is_rejected_without_a_body(self):
        for value, status in ((str(MAX_BODY_BYTES + 1), 413), ("9" * 5000, 413), ("-1", 400), ("x", 400)):
            self.assertEqual(self.send("POST", "/tasks", headers={"Content-Length": value})[0], status)


if __name__ == "__main__":
    unittest.main()
