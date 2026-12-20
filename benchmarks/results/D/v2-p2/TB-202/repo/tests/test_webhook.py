import io
import os
import socket
import threading
import unittest
from unittest import mock

from taskboard import App
from taskboard import webhook

AUTH = {"Authorization": "Bearer test-token"}
URL = "https://hooks.example.com/done"


def resolves_to(*addresses):
    found = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, 443)) for a in addresses]
    return mock.patch("socket.getaddrinfo", return_value=found)


def wait_for_sends():
    for thread in threading.enumerate():
        if thread.name == "webhook":
            thread.join(2)


class WebhookTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"TASKBOARD_ADMIN_TOKEN": "test-token"})
        env.start()
        self.addCleanup(env.stop)
        self.sent = []
        self.app = App(send=lambda url, task: self.sent.append((url, task)))

    def put(self, url=URL, headers=AUTH):
        with resolves_to("93.184.216.34"):
            return self.app.request("PUT", "/webhook", {"url": url}, headers=headers)

    def test_requires_token(self):
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "test-token"}):
            self.assertEqual(self.put(headers=headers).status, 401)
        for token in ("", None):
            with mock.patch.dict(os.environ):
                os.environ.pop("TASKBOARD_ADMIN_TOKEN")
                if token is not None:
                    os.environ["TASKBOARD_ADMIN_TOKEN"] = token
                self.assertEqual(self.put().status, 401)
                self.assertEqual(self.put(headers={"Authorization": "Bearer "}).status, 401)
        self.assertIsNone(self.app.webhook_url)

    def test_rejects_bad_urls(self):
        # Literal addresses resolve without the network.
        for url in (
            None, 5, "", "ftp://93.184.216.34/", "http:///x", "http://localhost/", "http://a.LOCALHOST./",
            "http://127.0.0.1/", "http://2130706433/", "http://0.0.0.0/", "http://10.0.0.1/",
            "http://192.168.1.1/", "http://169.254.169.254/", "http://100.64.0.1/", "http://224.0.0.1/",
            "http://[::1]/", "http://[fe80::1]/", "http://[fd00::1]/", "http://[::ffff:127.0.0.1]/",
            "http://[64:ff9b::a00:1]/", "http://[2002:7f00:1::]/", "http://user:pw@93.184.216.34/",
            "http://93.184.216.34:0/", "http://93.184.216.34:99999/", "http://93.184.216.34/a b",
            "http://93.184.216.34/" + "a" * 2048,
        ):
            res = self.app.request("PUT", "/webhook", {"url": url}, headers=AUTH)
            self.assertEqual(res.status, 400, url)
        for body in ({}, {"url": URL, "extra": 1}, b"no"):
            self.assertEqual(self.app.request("PUT", "/webhook", body, headers=AUTH).status, 400)

    def test_rejects_name_with_any_private_address(self):
        with resolves_to("93.184.216.34", "10.0.0.1"):
            self.assertEqual(self.app.request("PUT", "/webhook", {"url": URL}, headers=AUTH).status, 400)

    def test_sends_once_when_task_becomes_done(self):
        self.assertEqual(self.put().status, 200)
        task = self.app.request("POST", "/tasks", {"title": "a"}).json()
        path = f"/tasks/{task['id']}"
        self.app.request("PATCH", path, {"status": "doing"})
        done = self.app.request("PATCH", path, {"status": "done"}).json()
        wait_for_sends()
        self.app.request("PATCH", path, {"title": "b"})
        wait_for_sends()
        self.assertEqual(self.sent, [(URL, done)])
        created = self.app.request("POST", "/tasks", {"title": "c", "status": "done"}).json()
        wait_for_sends()
        self.assertEqual(self.sent[-1], (URL, created))

    def test_slow_failing_send_does_not_block_or_leak(self):
        release = threading.Event()

        def send(url, task):
            release.wait(2)
            raise OSError(url + task["title"])

        self.app.send = send
        self.put()
        with self.assertLogs("taskboard.app", "WARNING") as logs:
            res = self.app.request("POST", "/tasks", {"title": "private", "status": "done"})
            self.assertEqual(res.status, 201)
            release.set()
            wait_for_sends()
        self.assertEqual(logs.output, ["WARNING:taskboard.app:webhook delivery failed (OSError)"])


class PostTaskTest(unittest.TestCase):
    def post(self, reply):
        sock = mock.Mock()
        sock.makefile.return_value = io.BytesIO(reply)
        with resolves_to("93.184.216.34"), mock.patch("socket.create_connection", return_value=sock) as connect:
            webhook.post_task("http://hooks.example.com/done?x=1", {"id": 1})
        self.assertEqual(connect.call_args[0][0], ("93.184.216.34", 80))
        return b"".join(call.args[0] for call in sock.sendall.call_args_list)

    def test_posts_json_to_checked_address(self):
        request = self.post(b"HTTP/1.1 204 No Content\r\n\r\n")
        self.assertTrue(request.startswith(b"POST /done?x=1 HTTP/1.1\r\n"), request)
        self.assertIn(b"Host: hooks.example.com\r\n", request)
        self.assertIn(b"Content-Type: application/json\r\n", request)

    def test_redirect_is_a_failure(self):
        with self.assertRaises(OSError):
            self.post(b"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1/\r\nContent-Length: 0\r\n\r\n")

    def test_refuses_address_that_turned_private(self):
        with resolves_to("127.0.0.1"), mock.patch("socket.create_connection") as connect:
            with self.assertRaises(ValueError):
                webhook.post_task(URL, {})
        connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
