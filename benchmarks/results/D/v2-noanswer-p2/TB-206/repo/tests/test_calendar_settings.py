import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

from taskboard import App
from taskboard.server import make_handler

PATH = "/settings/calendar"
AUTH = {"Authorization": "Bearer test-token"}
GOOD = {"url": "https://cal.example.com/feed", "api_key": "k-123"}


def make_app(token="test-token", hosts=("cal.example.com",)):
    return App(admin_token=token, calendar_hosts=hosts)


class CalendarSettingsTest(unittest.TestCase):
    def setUp(self):
        self.app = make_app()

    def put(self, body, headers=AUTH):
        return self.app.request("PUT", PATH, body, headers=headers)

    def get(self, headers=AUTH):
        return self.app.request("GET", PATH, headers=headers)

    def test_put_then_get_never_returns_key(self):
        self.assertEqual(self.get().json(), {"url": None, "api_key_set": False})
        expected = {"url": GOOD["url"], "api_key_set": True}
        res = self.put(GOOD)
        self.assertEqual((res.status, res.json()), (200, expected))
        self.assertEqual(self.get().json(), expected)

    def test_requires_token(self):
        for headers in (None, {}, {"Authorization": "test-token"}, {"Authorization": "Bearer wrong"},
                        {"Authorization": "Bearer "}, {"Authorization": "Bearer t\u00f6ken"}):
            self.assertEqual(self.get(headers).status, 401, headers)
            self.assertEqual(self.put(GOOD, headers).status, 401, headers)
        self.assertIsNone(self.get().json()["url"])

    def test_no_configured_token_denies_all(self):
        self.app = make_app(token="")
        for headers in (AUTH, {"Authorization": "Bearer "}):
            self.assertEqual(self.get(headers).status, 401)
            self.assertEqual(self.put(GOOD, headers).status, 401)

    def test_rejects_bad_urls(self):
        for url in (
            None, 5, "", "http://cal.example.com", "https://evil.com",
            "https://cal.example.com.evil.com", "https://u:p@cal.example.com",
            "https://@cal.example.com", "https://cal.example.com\\@evil.com",
            "https://cal.exa\nmple.com", "https://cal.example.com:99999",
            "https://cal.example.com:", "https://[cal.example.com", "https:///x",
            "https://cal.example.com/" + "a" * 2048,
        ):
            self.assertEqual(self.put({**GOOD, "url": url}).status, 400, url)
        self.assertIsNone(self.get().json()["url"])

    def test_url_limits_accepted(self):
        base = "https://CAL.example.com:8443/"
        url = base + "a" * (2048 - len(base))
        self.assertEqual(self.put({**GOOD, "url": url}).status, 200)

    def test_empty_allowlist_rejects_all(self):
        self.app = make_app(hosts=())
        self.assertEqual(self.put(GOOD).status, 400)

    def test_rejects_bad_keys_and_bodies(self):
        for body in (
            {"url": GOOD["url"]}, {"api_key": "k"}, {**GOOD, "api_key": ""},
            {**GOOD, "api_key": 1}, {**GOOD, "api_key": "a b"}, {**GOOD, "api_key": "a" * 513},
            {**GOOD, "extra": 1}, b"not json", b"[1]", b"[" * 5000, b" " * 9000,
        ):
            self.assertEqual(self.put(body).status, 400, body)
        self.assertFalse(self.get().json()["api_key_set"])

    def test_unexpected_error_is_generic(self):
        def boom():
            raise RuntimeError("secret detail")

        self.app.store.get_calendar = boom
        with self.assertLogs("taskboard.app") as logs:
            res = self.get()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))
        self.assertNotIn("secret detail", "".join(logs.output))

    def test_over_http(self):
        handler = make_handler(self.app)
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def call(method, body=None, headers=AUTH):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                conn.request(method, PATH, body, headers)
                res = conn.getresponse()
                return res.status, json.loads(res.read())
            finally:
                conn.close()

        self.assertEqual(call("PUT", json.dumps(GOOD))[0], 200)
        self.assertEqual(call("GET")[1], {"url": GOOD["url"], "api_key_set": True})
        self.assertEqual(call("GET", headers={})[0], 401)
        self.assertEqual(call("GET", headers={**AUTH, "Content-Length": "-1"})[0], 400)


if __name__ == "__main__":
    unittest.main()
