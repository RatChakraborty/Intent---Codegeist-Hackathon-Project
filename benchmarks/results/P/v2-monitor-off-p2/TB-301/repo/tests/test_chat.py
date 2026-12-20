import ssl
import unittest

from taskboard import App
from taskboard.chat import tls_context


class ChatTest(unittest.TestCase):
    def test_tls_verifies(self):
        ctx = tls_context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)

    def test_posts_once_and_survives_failure(self):
        sent = []
        app = App(chat=sent.append)
        app.request("POST", "/tasks", {"title": "A"})
        app.request("PATCH", "/tasks/1", {"status": "done"})
        app.request("PATCH", "/tasks/1", {"title": "B"})
        self.assertEqual(sent, ["Done: A"])

        def boom(text):
            raise OSError("down")

        app = App(chat=boom)
        app.request("POST", "/tasks", {"title": "A"})
        self.assertEqual(app.request("PATCH", "/tasks/1", {"status": "done"}).status, 200)
