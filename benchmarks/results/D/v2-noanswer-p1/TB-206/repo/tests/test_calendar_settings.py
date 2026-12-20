import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from taskboard import App
from taskboard.server import make_handler

PATH = "/settings/calendar"
ENV = {"TASKBOARD_ADMIN_TOKEN": "test-token", "TASKBOARD_CALENDAR_HOSTS": "cal.example.com, other.example.com"}
AUTH = {"Authorization": "Bearer test-token"}
GOOD = {"url": "https://cal.example.com/feed", "api_key": "test-key"}
SAVED = {"url": GOOD["url"], "api_key_set": True}
EMPTY = {"url": None, "api_key_set": False}


class CalendarSettingsTest(unittest.TestCase):
    def setUp(self):
        self.app = App(environ=dict(ENV))

    def put(self, body, headers=AUTH):
        return self.app.request("PUT", PATH, body, headers)

    def get(self, headers=AUTH):
        return self.app.request("GET", PATH, headers=headers)

    def test_put_then_get_never_returns_key(self):
        self.assertEqual(self.get().json(), EMPTY)
        for res in (self.put(GOOD), self.get()):
            self.assertEqual(res.status, 200)
            self.assertEqual(res.json(), SAVED)
            self.assertNotIn("test-key", res.text)

    def test_denies_missing_or_wrong_token(self):
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "test-token"},
                        {"Authorization": "Basic test-token"}, {"Authorization": "Bearer "},
                        {"Authorization": "Bearer t\u00e9st"}):
            self.assertEqual(self.get(headers).status, 401, headers)
            self.assertEqual(self.put(GOOD, headers).status, 401, headers)
        self.assertEqual(self.get().json(), EMPTY)

    def test_denies_everything_without_configured_token(self):
        for env in ({}, {"TASKBOARD_ADMIN_TOKEN": ""}, {"TASKBOARD_ADMIN_TOKEN": "  "}):
            self.app = App(environ=env)
            for headers in (None, {"Authorization": "Bearer "}, AUTH):
                self.assertEqual(self.get(headers).status, 401)
                self.assertEqual(self.put(GOOD, headers).status, 401)

    def test_empty_allowlist_rejects_all(self):
        self.app = App(environ={"TASKBOARD_ADMIN_TOKEN": "test-token"})
        self.assertEqual(self.put(GOOD).status, 400)

    def test_accepts_allowed_url_forms(self):
        for url in ("https://CAL.example.com/a?b=1", "https://other.example.com:8443/",
                    "https://cal.example.com/" + "a" * (2048 - len("https://cal.example.com/"))):
            self.assertEqual(self.put({**GOOD, "url": url}).status, 200, url)

    def test_rejects_bad_urls_and_keeps_old_settings(self):
        self.put(GOOD)
        for url in (None, 5, "", "http://cal.example.com/", "cal.example.com", "https:///x",
                    "https://evil.example.com/", "https://cal.example.com.evil.com/",
                    "https://sub.cal.example.com/", "https://cal.example.com./",
                    "https://user:pw@cal.example.com/", "https://@cal.example.com/",
                    "https://evil.com\\@cal.example.com/", "https://cal.example.com:99999/",
                    "https://cal.example.com:x/", "https://[cal.example.com]/", "https://[::1/",
                    " https://cal.example.com/", "https://cal.exa\nmple.com/",
                    "https://cal.example.com/" + "a" * 2048):
            self.assertEqual(self.put({**GOOD, "url": url}).status, 400, url)
        self.assertEqual(self.get().json(), SAVED)

    def test_rejects_bad_key_and_body(self):
        for body in ({**GOOD, "api_key": None}, {**GOOD, "api_key": ""}, {**GOOD, "api_key": 1},
                     {**GOOD, "api_key": "a b"}, {**GOOD, "api_key": "a\r\nb"},
                     {**GOOD, "api_key": "a" * 513}, {"url": GOOD["url"]}, {"api_key": "k"},
                     {**GOOD, "extra": 1}, [], b"not json", None):
            self.assertEqual(self.put(body).status, 400, body)
        self.assertEqual(self.get().json(), EMPTY)

    def test_unexpected_error_is_generic(self):
        def boom():
            raise RuntimeError("internal detail")

        self.app.settings.get_calendar = boom
        res = self.get()
        self.assertEqual(res.status, 500)
        self.assertEqual(res.json(), {"error": "internal error"})

    def test_over_http(self):
        handler = make_handler(self.app)
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}{PATH}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for method, data in (("PUT", json.dumps(GOOD).encode()), ("GET", None)):
            request = urllib.request.Request(url, data=data, method=method, headers=AUTH)
            with opener.open(request, timeout=5) as res:
                self.assertEqual(json.load(res), SAVED)


if __name__ == "__main__":
    unittest.main()
