import unittest

from taskboard import App


class PrintPageTest(unittest.TestCase):
    def setUp(self):
        self.app = App()

    def page(self, **fields):
        fields.setdefault("title", "Write report")
        task = self.app.request("POST", "/tasks", fields).json()
        res = self.app.request("GET", f"/tasks/{task['id']}/print")
        self.assertEqual(res.status, 200)
        self.assertEqual(res.headers["Content-Type"], "text/html; charset=utf-8")
        return res.text

    def test_shows_fields(self):
        page = self.page(description="line one\n  line two", status="doing", assignee="ana")
        self.assertIn("<h1>Write report</h1>", page)
        self.assertIn("<dd>doing</dd>", page)
        self.assertIn("<dd>ana</dd>", page)
        self.assertIn("line one\n  line two", page)
        self.assertIn("<dd>Unassigned</dd>", self.page())

    def test_escapes_every_field(self):
        attack = "<script>x</script>"
        page = self.page(title=attack, description=attack, assignee=attack)
        self.assertNotIn("<script>", page)
        self.assertEqual(page.count("&lt;script&gt;"), 4)

    def test_links_http_and_https_only(self):
        page = self.page(description="http://a.test HTTPS://b.test ftp://c.test javascript:alert(1) www.d.test http://")
        self.assertIn('<a href="http://a.test">http://a.test</a>', page)
        self.assertIn('<a href="HTTPS://b.test">HTTPS://b.test</a>', page)
        self.assertEqual(page.count("<a "), 2)

    def test_link_boundaries_and_escaping(self):
        page = self.page(description='(see https://a.test/x_(y)?p=1&q=2). "https://b.test/"<b>')
        self.assertIn('(see <a href="https://a.test/x_(y)?p=1&amp;q=2">https://a.test/x_(y)?p=1&amp;q=2</a>).', page)
        self.assertIn('&quot;<a href="https://b.test/">https://b.test/</a>&quot;&lt;b&gt;', page)

    def test_lone_surrogate_still_renders(self):
        self.assertIn("a?b", self.page(description="a\ud800b"))

    def test_missing_and_oversized_id(self):
        self.assertEqual(self.app.request("GET", "/tasks/99/print").status, 404)
        self.assertEqual(self.app.request("GET", f"/tasks/{'9' * 5000}/print").status, 400)


if __name__ == "__main__":
    unittest.main()
