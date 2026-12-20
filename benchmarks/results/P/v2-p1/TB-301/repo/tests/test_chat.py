import ssl
import unittest
from unittest import mock

from taskboard import App, chat


class ChatTest(unittest.TestCase):
    def test_posts_once_when_done(self):
        sent = []
        app = App(chat=sent.append)
        app.request("POST", "/tasks", {"title": "A"})
        self.assertEqual(app.request("PATCH", "/tasks/1", {"status": "done"}).status, 200)
        app.request("PATCH", "/tasks/1", {"status": "done"})
        self.assertEqual(sent, ["Task done: A"])

    def test_chat_failure_does_not_fail_patch(self):
        def boom(text):
            raise RuntimeError("x")

        app = App(chat=boom)
        app.request("POST", "/tasks", {"title": "A"})
        self.assertEqual(app.request("PATCH", "/tasks/1", {"status": "done"}).status, 200)

    def test_tls_verifies(self):
        ctx = chat.tls_context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)

    def test_non_https_skipped(self):
        env = {"TASKBOARD_CHAT_URL": "http://x"}
        with mock.patch.dict("os.environ", env), mock.patch("urllib.request.urlopen") as u:
            chat.post("hi")
            u.assert_not_called()
