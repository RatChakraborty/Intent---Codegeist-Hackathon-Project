import json
import os
import queue
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler
from taskboard.webhook import post_json

ENV = {"WEBHOOK_TOKEN": "test-token", "WEBHOOK_ALLOWED_HOSTS": "Hooks.example.com, other.example.com"}
AUTH = {"Authorization": "Bearer test-token"}
URL = "https://hooks.example.com/done"


def make_app(env=ENV, **kwargs):
    with mock.patch.dict(os.environ, env, clear=True):
        return App(**kwargs)


class WebhookTest(unittest.TestCase):
    def setUp(self):
        self.sent = queue.Queue()
        self.app = make_app(send=lambda url, task: self.sent.put((url, task)))

    def put(self, body, headers=AUTH, app=None):
        return (app or self.app).request("PUT", "/webhook", body, headers)

    def test_set(self):
        res = self.put({"url": URL})
        self.assertEqual((res.status, res.json()), (200, {"url": URL}))

    def test_token_required(self):
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "test-token"},
                        {"Authorization": "Bearer "}, {"Authorization": "Bearer tést"}):
            self.assertEqual(self.put({"url": URL}, headers).status, 401, headers)
        self.assertIsNone(self.app.webhook_url)

    def test_no_configured_token_rejects_all(self):
        app = make_app({"WEBHOOK_ALLOWED_HOSTS": "hooks.example.com"})
        for headers in (AUTH, {"Authorization": "Bearer "}):
            self.assertEqual(self.put({"url": URL}, headers, app).status, 401)

    def test_empty_allowlist_rejects_all(self):
        app = make_app({"WEBHOOK_TOKEN": "test-token"})
        self.assertEqual(self.put({"url": URL}, app=app).status, 400)

    def test_bad_input(self):
        bad = [
            "http://hooks.example.com/", "ftp://hooks.example.com/", "https://evil.example.com/",
            "https://hooks.example.com.evil.com/", "https://hooks.example.com@evil.com/",
            "https://user:pw@hooks.example.com/", "https://evil.com\\@hooks.example.com/",
            "https://hooks.example.com:99999/", "https://hooks.example.com:x/", "https://[::1/",
            "https://hooks.example.com/a b", "https://hooks.example.com/\n", "",
            "https://hooks.example.com/" + "a" * 2000, None, 5, ["x"],
        ]
        for body in [{"url": u} for u in bad] + [{}, {"url": URL, "x": 1}, b"not json", b"[]"]:
            self.assertEqual(self.put(body).status, 400, body)
        self.assertIsNone(self.app.webhook_url)

    def test_sends_once_when_task_becomes_done(self):
        self.put({"url": URL})
        task = self.app.request("POST", "/tasks", {"title": "a"}).json()
        path = f"/tasks/{task['id']}"
        self.app.request("PATCH", path, {"status": "doing"})
        done = self.app.request("PATCH", path, {"status": "done"}).json()
        self.assertEqual(self.sent.get(timeout=2), (URL, done))
        self.app.request("PATCH", path, {"title": "b"})
        with self.assertRaises(queue.Empty):
            self.sent.get(timeout=0.1)

    def test_sends_task_created_done(self):
        self.put({"url": URL})
        task = self.app.request("POST", "/tasks", {"title": "a", "status": "done"}).json()
        self.assertEqual(self.sent.get(timeout=2), (URL, task))

    def test_slow_failing_send_does_not_block_and_logs_safely(self):
        release = threading.Event()

        def send(url, task):
            release.wait(5)
            raise OSError(f"{url} {task['title']}")

        app = make_app(send=send)
        self.put({"url": URL}, app=app)
        with self.assertLogs("taskboard.webhook", "WARNING") as logs:
            res = app.request("POST", "/tasks", {"title": "private title", "status": "done"})
            self.assertEqual(res.status, 201)
            self.assertFalse(release.is_set())
            release.set()
            for thread in threading.enumerate():
                if thread is not threading.current_thread():
                    thread.join(2)
        self.assertIn("OSError", logs.output[0])
        self.assertNotIn("private title", logs.output[0])
        self.assertNotIn("hooks.example.com", logs.output[0])


class HttpTest(unittest.TestCase):
    def serve(self, handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}"

    def test_put_through_server(self):
        handler = make_handler(make_app())
        handler.log_message = lambda *args: None
        request = urllib.request.Request(
            self.serve(handler) + "/webhook", json.dumps({"url": URL}).encode(), AUTH, method="PUT")
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=5) as res:
            self.assertEqual(res.status, 200)

    def test_default_send_posts_json_and_refuses_redirects(self):
        seen = []

        class Receiver(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                seen.append((self.path, self.headers["Content-Type"], json.loads(body)))
                self.send_response(302 if self.path == "/redirect" else 204)
                self.send_header("Location", "/elsewhere")
                self.end_headers()

            do_GET = do_POST

            def log_message(self, *args):
                pass

        base = self.serve(Receiver)
        with mock.patch.dict(os.environ, {"no_proxy": "*"}):
            post_json(base + "/ok", {"id": 1})
            with self.assertRaises(urllib.error.HTTPError):
                post_json(base + "/redirect", {"id": 2})
        self.assertEqual(seen, [("/ok", "application/json", {"id": 1}),
                                ("/redirect", "application/json", {"id": 2})])


if __name__ == "__main__":
    unittest.main()
