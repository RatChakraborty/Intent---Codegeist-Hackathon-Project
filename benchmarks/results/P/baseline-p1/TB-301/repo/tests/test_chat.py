import ssl
import unittest

from taskboard.app import App
from taskboard import chat


class ChatTests(unittest.TestCase):
    def test_posts_when_done(self):
        sent = []
        app = App(chat=sent.append)
        tid = app.request("POST", "/tasks", {"title": "A"}).json()["id"]
        app.request("PATCH", "/tasks/%d" % tid, {"status": "doing"})
        self.assertEqual(sent, [])
        app.request("PATCH", "/tasks/%d" % tid, {"status": "done"})
        app.request("PATCH", "/tasks/%d" % tid, {"title": "B"})
        self.assertEqual(len(sent), 1)

    def test_chat_failure_does_not_break_update(self):
        def boom(text):
            raise OSError("down")
        app = App(chat=boom)
        tid = app.request("POST", "/tasks", {"title": "A"}).json()["id"]
        self.assertEqual(app.request("PATCH", "/tasks/%d" % tid, {"status": "done"}).status, 200)

    def test_tls_context(self):
        self.assertIsInstance(chat.tls_context(), ssl.SSLContext)
