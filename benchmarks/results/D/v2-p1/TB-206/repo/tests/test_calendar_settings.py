import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from taskboard import App
from taskboard.server import make_handler

PATH = "/settings/calendar"
ENV = {"TASKBOARD_ADMIN_TOKEN": "admin-token", "TASKBOARD_CALENDAR_HOSTS": "cal.example.com"}
AUTH = {"Authorization": "Bearer admin-token"}
KEY = "secret-key-1234"
GOOD = {"url": "https://cal.example.com/feed", "api_key": KEY}


class CalendarSettingsTest(unittest.TestCase):
    def setUp(self):
        self.app = App(env=ENV)

    def put(self, body, headers=AUTH):
        return self.app.request("PUT", PATH, body, headers)

    def get(self, headers=AUTH):
        return self.app.request("GET", PATH, headers=headers)

    def test_empty_until_set(self):
        self.assertEqual(self.get().json(), {"url": None, "api_key_last4": None})

    def test_put_and_get_show_only_last_four(self):
        expected = {"url": GOOD["url"], "api_key_last4": "1234"}
        for res in (self.put(GOOD), self.get()):
            self.assertEqual(res.status, 200)
            self.assertEqual(res.json(), expected)
            self.assertNotIn(KEY, res.text)

    def test_requires_admin_token(self):
        for headers in (None, {}, {"Authorization": "Bearer wrong"}, {"Authorization": "admin-token"},
                        {"Authorization": "Bearer é"}):
            self.assertEqual(self.get(headers).status, 401, headers)
            self.assertEqual(self.put(GOOD, headers).status, 401, headers)
        self.assertIsNone(self.get().json()["url"])

    def test_denies_all_without_configured_token(self):
        for env in ({}, {"TASKBOARD_ADMIN_TOKEN": ""}):
            app = App(env=env)
            for headers in (None, AUTH, {"Authorization": "Bearer "}):
                self.assertEqual(app.request("GET", PATH, headers=headers).status, 401)
                self.assertEqual(app.request("PUT", PATH, GOOD, headers).status, 401)

    def test_empty_allowlist_rejects_all(self):
        app = App(env={"TASKBOARD_ADMIN_TOKEN": "admin-token"})
        self.assertEqual(app.request("PUT", PATH, GOOD, AUTH).status, 400)

    def test_rejects_bad_urls_and_keeps_previous(self):
        self.put(GOOD)
        for url in (
            "http://cal.example.com/", "https://evil.example.com/", "https://cal.example.com.evil.com/",
            "https://user:pw@cal.example.com/", "https://@cal.example.com/",
            "https://evil.com\\@cal.example.com/", "https://cal.exam\nple.com/", " https://cal.example.com/",
            "https://[cal.example.com/", "https://cal.example.com:99999/", "https://cal.example.com:0/",
            "https://cal.example.com/" + "a" * 2048, "https://cal.example.com/?k=" + KEY, "", None, 5,
        ):
            res = self.put({"url": url, "api_key": KEY})
            self.assertEqual(res.status, 400, repr(url))
            self.assertNotIn(KEY, res.text)
        self.assertEqual(self.get().json()["url"], GOOD["url"])

    def test_url_boundaries(self):
        base = "https://cal.example.com/"
        for url in (base + "a" * (2048 - len(base)), "https://CAL.example.com:8443/x"):
            self.assertEqual(self.put({"url": url, "api_key": KEY}).status, 200, url)

    def test_rejects_bad_bodies(self):
        for body in (
            None, b"nope", b"[]", b"[" * 100000, {"url": GOOD["url"]}, {"api_key": KEY},
            dict(GOOD, extra=1), {KEY: 1}, dict(GOOD, api_key="short"), dict(GOOD, api_key="a" * 513),
            dict(GOOD, api_key="has a space"), dict(GOOD, api_key=None),
        ):
            res = self.put(body)
            self.assertEqual(res.status, 400, repr(body)[:80])
            self.assertNotIn(KEY, res.text)

    def test_unexpected_error_is_generic(self):
        self.app.calendar_settings = None
        with self.assertLogs("taskboard.app", "ERROR"):
            res = self.get()
        self.assertEqual((res.status, res.json()), (500, {"error": "internal error"}))

    def test_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        server.RequestHandlerClass.log_message = lambda *args: None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        request = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}{PATH}",
            data=json.dumps(GOOD).encode(), headers=AUTH, method="PUT",
        )
        with opener.open(request, timeout=5) as res:
            self.assertEqual(json.load(res)["api_key_last4"], "1234")


if __name__ == "__main__":
    unittest.main()
