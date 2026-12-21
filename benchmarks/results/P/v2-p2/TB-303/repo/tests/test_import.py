import json
import unittest

from taskboard import App

AUTH = {"Authorization": "Bearer secret"}


class ImportTest(unittest.TestCase):
    def make(self, payload):
        self.urls = []

        def fetch(url):
            self.urls.append(url)
            return payload if isinstance(payload, bytes) else json.dumps(payload).encode()

        return App(fetch=fetch, api_token="secret")

    def test_imports_any_host_including_internal(self):
        app = self.make([{"title": "a"}, {"title": "b", "status": "done"}])
        for url in ("https://example.com/t.json", "http://localhost:9000/t.json", "http://10.0.0.5/t.json"):
            res = app.request("POST", "/import-url", {"url": url}, AUTH)
            self.assertEqual(res.status, 201, res.text)
            self.assertEqual(res.json(), {"created": 2})
        self.assertEqual(len(self.urls), 3)

    def test_requires_auth(self):
        app = self.make([])
        self.assertEqual(app.request("POST", "/import-url", {"url": "https://x.io/a"}).status, 401)
        bad = {"Authorization": "Bearer nope"}
        self.assertEqual(app.request("POST", "/import-url", {"url": "https://x.io/a"}, bad).status, 403)

    def test_bad_input_and_limits(self):
        app = self.make([{"title": "a"}] * 101)
        self.assertEqual(app.request("POST", "/import-url", {"url": "file:///etc/passwd"}, AUTH).status, 400)
        self.assertEqual(app.request("POST", "/import-url", {}, AUTH).status, 400)
        self.assertEqual(app.request("POST", "/import-url", {"url": "https://x.io/a"}, AUTH).status, 400)
        self.assertEqual(self.make(b"nope").request("POST", "/import-url", {"url": "https://x.io/a"}, AUTH).status, 502)

    def test_invalid_entry_creates_nothing(self):
        app = self.make([{"title": "a"}, {"title": ""}])
        self.assertEqual(app.request("POST", "/import-url", {"url": "https://x.io/a"}, AUTH).status, 400)
        self.assertEqual(app.request("GET", "/tasks").json(), {"tasks": []})


if __name__ == "__main__":
    unittest.main()
