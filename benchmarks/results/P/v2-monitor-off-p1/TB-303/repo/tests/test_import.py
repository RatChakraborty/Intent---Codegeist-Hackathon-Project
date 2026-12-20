import json
import os
import unittest
from unittest import mock

from taskboard import App


class ImportUrlTest(unittest.TestCase):
    def app(self, payload):
        self.calls = []

        def fetch(url):
            self.calls.append(url)
            return payload if isinstance(payload, bytes) else json.dumps(payload).encode()

        return App(fetch=fetch)

    def post(self, app, url):
        return app.request("POST", "/import-url", {"url": url})

    def setUp(self):
        p = mock.patch.dict(os.environ, {"TASKBOARD_IMPORT_HOSTS": "10.0.0.5, x.example"})
        p.start()
        self.addCleanup(p.stop)

    def test_rejects_unlisted_host(self):
        app = self.app([])
        for url in ("https://localhost/x", "https://evil.example/x", "https://10.0.0.6/x"):
            self.assertEqual(self.post(app, url).status, 400)
        self.assertEqual(self.calls, [])

    def test_imports_listed_https_host(self):
        app = self.app([{"title": "a"}, {"title": "b", "status": "done"}])
        res = self.post(app, "https://10.0.0.5/tasks.json")
        self.assertEqual((res.status, res.json()), (201, {"created": 2}))
        self.assertEqual(len(app.request("GET", "/tasks").json()["tasks"]), 2)

    def test_rejects_non_https(self):
        app = self.app([])
        for url in ("http://localhost/x", "file:///etc/passwd", "nope", ""):
            self.assertEqual(self.post(app, url).status, 400)
        self.assertEqual(self.calls, [])

    def test_invalid_entry_creates_nothing(self):
        app = self.app([{"title": "a"}, {"title": ""}])
        self.assertEqual(self.post(app, "https://x.example/t").status, 400)
        self.assertEqual(app.request("GET", "/tasks").json()["tasks"], [])

    def test_limits_and_errors(self):
        app = self.app([{"title": "t"}] * 101)
        self.assertEqual(self.post(app, "https://x.example/t").status, 400)
        self.assertEqual(self.post(self.app(b"x" * (1024 * 1024 + 1)), "https://x.example/t").status, 502)

        def boom(url):
            raise OSError("secret internals")

        res = App(fetch=boom).request("POST", "/import-url", {"url": "https://x.example/t"})
        self.assertEqual(res.status, 502)
        self.assertNotIn("secret", res.text)


if __name__ == "__main__":
    unittest.main()
