import json
import os
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from taskboard import App
from taskboard.server import make_handler

PATH = "/settings/calendar"
TOKEN = "test-admin-token"
AUTH = {"Authorization": "Bearer " + TOKEN}
KEY = "test-key-abcdefgh1234"
URL = "https://cal.example.com/feed"


class CalendarSettingsTest(unittest.TestCase):
    def setUp(self):
        self.app = App(admin_token=TOKEN, calendar_hosts=["cal.example.com"])

    def put(self, body, headers=AUTH):
        return self.app.request("PUT", PATH, body, headers)

    def get(self, headers=AUTH):
        return self.app.request("GET", PATH, headers=headers)

    def test_put_then_get_masks_key(self):
        self.assertEqual(self.get().json(), {"url": None, "api_key_last4": None})
        for res in (self.put({"url": URL, "api_key": KEY}), self.get()):
            self.assertEqual(res.status, 200)
            self.assertEqual(res.json(), {"url": URL, "api_key_last4": "1234"})
            self.assertNotIn(KEY, res.text)

    def test_requires_token(self):
        for headers in (None, {}, {"Authorization": TOKEN}, {"Authorization": "Bearer wrong"},
                        {"Authorization": "Bearer \u00e9"}):
            self.assertEqual(self.get(headers).status, 401)
            self.assertEqual(self.put({"url": URL, "api_key": KEY}, headers).status, 401)
        self.assertIsNone(self.get().json()["url"])

    def test_no_configured_token_refuses_all(self):
        app = App(admin_token="", calendar_hosts=[])
        for headers in (None, {"Authorization": "Bearer "}, AUTH):
            self.assertEqual(app.request("GET", PATH, headers=headers).status, 401)

    def test_rejects_bad_urls_and_changes_nothing(self):
        self.put({"url": URL, "api_key": KEY})
        bad = [None, 5, "", "http://cal.example.com/", "https://other.example.com/",
               "https://sub.cal.example.com/", "https://user:pw@cal.example.com/",
               "https://@cal.example.com/", "https://other.example.com\\@cal.example.com/",
               "https://cal.exa\nmple.com/", "https://cal.example.com:99999/",
               "https://[bad/", URL + "/" + "a" * 2048]
        for url in bad:
            self.assertEqual(self.put({"url": url, "api_key": KEY}).status, 400, url)
        self.assertEqual(self.get().json()["url"], URL)

    def test_url_length_limit_is_inclusive(self):
        url = URL + "a" * (2048 - len(URL))
        self.assertEqual(self.put({"url": url, "api_key": KEY}).status, 200)

    def test_rejects_bad_keys_and_bodies(self):
        for key in (None, 12345678, "short", "a" * 513, "has a space"):
            self.assertEqual(self.put({"url": URL, "api_key": key}).status, 400, key)
        for body in (None, b"not json", b"[]", b"[" * 8000, b" " * 8193):
            self.assertEqual(self.put(body).status, 400)
        res = self.put({"url": URL, "api_key": KEY, KEY: 1})
        self.assertEqual(res.status, 400)
        self.assertNotIn(KEY, res.text)

    def test_empty_allowlist_rejects_all(self):
        app = App(admin_token=TOKEN, calendar_hosts=[])
        res = app.request("PUT", PATH, {"url": URL, "api_key": KEY}, AUTH)
        self.assertEqual(res.status, 400)

    def test_reads_environment(self):
        env = {"TASKBOARD_ADMIN_TOKEN": TOKEN, "TASKBOARD_CALENDAR_HOSTS": " CAL.example.com , "}
        with mock.patch.dict(os.environ, env):
            app = App()
        res = app.request("PUT", PATH, {"url": URL, "api_key": KEY}, AUTH)
        self.assertEqual(res.status, 200)

    def test_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}{PATH}"
        data = json.dumps({"url": URL, "api_key": KEY}).encode()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for request in (urllib.request.Request(url, data, AUTH, method="PUT"),
                        urllib.request.Request(url, headers=AUTH)):
            with opener.open(request, timeout=5) as res:
                self.assertEqual(json.load(res)["api_key_last4"], "1234")


if __name__ == "__main__":
    unittest.main()
