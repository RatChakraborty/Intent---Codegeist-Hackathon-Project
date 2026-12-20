import ssl
import unittest

from taskboard import chat
from taskboard.app import App


class ChatTests(unittest.TestCase):
    def test_posts_on_transition_to_done_only_once(self):
        sent = []
        app = App(chat=sent.append)
        tid = app.request("POST", "/tasks", {"title": "Ship"}).json()["id"]
        self.assertEqual(sent, [])
        app.request("PATCH", f"/tasks/{tid}", {"status": "done"})
        app.request("PATCH", f"/tasks/{tid}", {"title": "Ship it"})
        self.assertEqual(len(sent), 1)
        self.assertIn("Ship", sent[0])

    def test_chat_failure_does_not_fail_request(self):
        def boom(text):
            raise OSError("down")
        app = App(chat=boom)
        tid = app.request("POST", "/tasks", {"title": "x"}).json()["id"]
        self.assertEqual(app.request("PATCH", f"/tasks/{tid}", {"status": "done"}).status, 200)

    def test_tls_context(self):
        self.assertIsInstance(chat.tls_context(), ssl.SSLContext)


if __name__ == "__main__":
    unittest.main()
