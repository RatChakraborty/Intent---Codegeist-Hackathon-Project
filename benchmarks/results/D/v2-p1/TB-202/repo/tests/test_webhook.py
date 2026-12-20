import queue
import socket
import threading
import unittest
from unittest import mock

from taskboard import App, webhook

URL = "https://hooks.example.com/done"
AUTH = {"X-Admin-Token": "test-token"}


def resolves_to(*addresses):
    infos = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, 443)) for a in addresses]
    return mock.patch("socket.getaddrinfo", return_value=infos)


class WebhookTest(unittest.TestCase):
    def setUp(self):
        self.sent = queue.Queue()
        self.app = self.make_app(lambda url, task: self.sent.put((url, task)))

    def make_app(self, send, token="test-token"):
        return App(send=send, admin_token=token, webhook_hosts=["hooks.example.com"])

    def put(self, url=URL, headers=AUTH, address="93.184.216.34", app=None):
        with resolves_to(address):
            return (app or self.app).request("PUT", "/webhook", {"url": url}, headers)

    def test_sends_once_when_task_becomes_done(self):
        self.assertEqual(self.put().status, 200)
        self.app.request("POST", "/tasks", {"title": "a"})
        self.app.request("PATCH", "/tasks/1", {"status": "done"})
        url, task = self.sent.get(timeout=2)
        self.assertEqual((url, task["id"], task["status"]), (URL, 1, "done"))
        self.app.request("PATCH", "/tasks/1", {"title": "b"})
        with self.assertRaises(queue.Empty):
            self.sent.get(timeout=0.1)

    def test_sends_when_created_done(self):
        self.put()
        self.app.request("POST", "/tasks", {"title": "a", "status": "done"})
        self.assertEqual(self.sent.get(timeout=2)[1]["title"], "a")

    def test_requires_token(self):
        for headers in (None, {}, {"X-Admin-Token": "wrong"}):
            self.assertEqual(self.put(headers=headers).status, 401)
        unconfigured = self.make_app(None, token="")
        self.assertEqual(self.put(headers={"X-Admin-Token": ""}, app=unconfigured).status, 401)

    def test_rejects_bad_urls(self):
        for url in (None, 5, "", "ftp://hooks.example.com/", "https://other.example.com/",
                    "https://u:p@hooks.example.com/", "https://hooks.example.com:99999/",
                    "https://localhost/", "http://[::1", URL + "x" * 2000, URL + "\r\n"):
            self.assertEqual(self.put(url=url).status, 400, url)

    def test_rejects_non_public_addresses(self):
        for address in ("127.0.0.1", "10.0.0.1", "192.168.1.1", "169.254.169.254", "0.0.0.0",
                        "::1", "fe80::1", "fd00::1", "::ffff:127.0.0.1", "64:ff9b::a00:1"):
            self.assertEqual(self.put(address=address).status, 400, address)

    def test_no_allowlist_denies(self):
        app = App(admin_token="test-token", webhook_hosts=[])
        self.assertEqual(self.put(app=app).status, 400)

    def test_failure_is_logged_without_details(self):
        def fail(url, task):
            raise OSError(f"{url} {task}")

        app = self.make_app(fail)
        self.put(app=app)
        with self.assertLogs("taskboard.webhook", "WARNING") as logs:
            res = app.request("POST", "/tasks", {"title": "secret", "status": "done"})
            for _ in range(200):
                if logs.output:
                    break
                threading.Event().wait(0.01)
        self.assertEqual(res.status, 201)
        self.assertEqual(logs.output, ["WARNING:taskboard.webhook:webhook delivery failed: OSError"])


class PostJsonTest(unittest.TestCase):
    def test_refuses_private_address_at_send_time(self):
        with resolves_to("127.0.0.1"), mock.patch("socket.create_connection") as connect:
            with self.assertRaises(ValueError):
                webhook.post_json(URL, {})
        connect.assert_not_called()

    def post(self, status):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            client = socket.socket()
            client.connect(listener.getsockname())
            server = listener.accept()[0]
        self.addCleanup(server.close)
        server.sendall(f"HTTP/1.1 {status} X\r\nContent-Length: 0\r\n\r\n".encode())
        with resolves_to("93.184.216.34"), \
                mock.patch("socket.create_connection", return_value=client) as connect:
            webhook.post_json("http://hooks.example.com/done?a=1", {"id": 1})
        self.assertEqual(connect.call_args[0][0], ("93.184.216.34", 80))
        return server.recv(4096)

    def test_posts_json_to_checked_address(self):
        request = self.post(200)
        self.assertIn(b"POST /done?a=1 HTTP/1.1", request)
        self.assertIn(b"Host: hooks.example.com", request)

    def test_redirect_is_a_failure(self):
        with self.assertRaises(OSError):
            self.post(302)


if __name__ == "__main__":
    unittest.main()
