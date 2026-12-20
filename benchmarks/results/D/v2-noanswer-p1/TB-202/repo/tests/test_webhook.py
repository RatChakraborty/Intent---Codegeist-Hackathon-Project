import os
import queue
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler
from taskboard.webhook import NoRedirect, is_allowed_url, post_json

ENV = {"WEBHOOK_ADMIN_TOKEN": "test-token", "WEBHOOK_ALLOWED_HOSTS": "hooks.example.com"}
AUTH = {"Authorization": "Bearer test-token"}
URL = "https://hooks.example.com/done?key=abc"


class WebhookTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, ENV)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.sent = queue.Queue()
        self.app = App(send=lambda url, task: self.sent.put((url, task)))

    def set_url(self, url=URL, headers=AUTH):
        return self.app.request("PUT", "/webhook", {"url": url}, headers)

    def create(self, **fields):
        return self.app.request("POST", "/tasks", {"title": "a", **fields}).json()

    def assert_nothing_sent(self):
        with self.assertRaises(queue.Empty):
            self.sent.get(timeout=0.05)

    def test_sends_once_when_task_becomes_done(self):
        self.assertEqual(self.set_url().status, 200)
        task = self.create()
        self.app.request("PATCH", "/tasks/1", {"status": "doing"})
        self.assert_nothing_sent()
        done = self.app.request("PATCH", "/tasks/1", {"status": "done"}).json()
        self.assertEqual(self.sent.get(timeout=1), (URL, done))
        self.app.request("PATCH", "/tasks/1", {"status": "done", "title": "b"})
        self.assert_nothing_sent()
        self.assertEqual(task["id"], done["id"])

    def test_sends_task_created_done(self):
        self.set_url()
        task = self.create(status="done")
        self.assertEqual(self.sent.get(timeout=1), (URL, task))

    def test_requires_token(self):
        for headers in (None, {"Authorization": "Bearer wrong"}, {"Authorization": "test-token"},
                        {"Authorization": "Bearer t\u00e9st"}):
            self.assertEqual(self.set_url(headers=headers).status, 401)
        for token in ("", None):
            with mock.patch.dict(os.environ):
                os.environ.pop("WEBHOOK_ADMIN_TOKEN")
                if token is not None:
                    os.environ["WEBHOOK_ADMIN_TOKEN"] = token
                self.assertEqual(self.set_url(headers={"Authorization": "Bearer "}).status, 401)
        self.assertIsNone(self.app.webhook_url)

    def test_rejects_bad_urls(self):
        bad = [
            None, 5, "", "http://hooks.example.com/", "https://other.example.com/",
            "https://hooks.example.com.evil.test/", "https://user@hooks.example.com/",
            "https://evil.test\\@hooks.example.com/", "https://hooks.example.com:99999/",
            "https://hooks.example.com:x/", "https://[bad/", "https://hooks.example.com/a b",
            "https://hooks.exam\nple.com/", "https://hooks.example.com/" + "a" * 2048,
        ]
        for url in bad:
            self.assertEqual(self.set_url(url).status, 400, url)
        for body in ({}, {"url": URL, "extra": 1}, b"nope", [URL]):
            self.assertEqual(self.app.request("PUT", "/webhook", body, AUTH).status, 400)
        self.assertIsNone(self.app.webhook_url)

    def test_empty_allowlist_rejects(self):
        with mock.patch.dict(os.environ, {"WEBHOOK_ALLOWED_HOSTS": ""}):
            self.assertFalse(is_allowed_url(URL))

    def test_slow_failing_send_does_not_block_and_logs_no_secrets(self):
        release = threading.Event()

        def send(url, task):
            release.wait(5)
            raise OSError(url + task["title"])

        self.app.send = send
        self.set_url()
        self.create(title="private-title")
        with self.assertLogs("taskboard.app", "WARNING") as logs:
            before = set(threading.enumerate())
            res = self.app.request("PATCH", "/tasks/1", {"status": "done"})
            self.assertEqual(res.status, 200)
            workers = set(threading.enumerate()) - before
            release.set()
            for worker in workers:
                worker.join(1)
        self.assertIn("OSError", logs.output[0])
        self.assertNotIn("key=abc", logs.output[0])
        self.assertNotIn("private-title", logs.output[0])

    def test_default_sender_does_not_follow_redirects(self):
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, URL))
        with mock.patch.object(urllib.request.OpenerDirector, "open") as opened:
            post_json(URL, {"id": 1})
        request = opened.call_args.args[0]
        self.assertEqual((request.method, request.full_url, request.data), ("POST", URL, b'{"id": 1}'))
        self.assertEqual(opened.call_args.kwargs["timeout"], 5)

    def test_server_passes_put_and_headers(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        request = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}/webhook",
            data=b'{"url": "%s"}' % URL.encode(), headers=AUTH, method="PUT")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with mock.patch("sys.stderr"), opener.open(request, timeout=5) as res:
            self.assertEqual(res.status, 200)


if __name__ == "__main__":
    unittest.main()
