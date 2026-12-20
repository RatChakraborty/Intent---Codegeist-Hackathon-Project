import unittest

from taskboard import App
from taskboard.printpage import linkify


def link(url):
    return f'<a href="{url}" rel="noopener noreferrer">{url}</a>'


class PrintPageTest(unittest.TestCase):
    def setUp(self):
        self.app = App()

    def page(self, **fields):
        fields.setdefault("title", "Write report")
        task = self.app.request("POST", "/tasks", fields).json()
        return self.app.request("GET", f"/tasks/{task['id']}/print")

    def test_shows_fields(self):
        res = self.page(description="Details", status="doing", assignee="ana")
        self.assertEqual(res.status, 200)
        self.assertEqual(res.headers["Content-Type"], "text/html; charset=utf-8")
        for text in ("Write report", "Details", "doing", "ana"):
            self.assertIn(text, res.text)

    def test_unassigned(self):
        self.assertIn("Unassigned", self.page().text)

    def test_escapes_every_field(self):
        res = self.page(title="<b>t</b>", description="<script>d</script>", assignee="<i>a</i>")
        for raw in ("<b>", "<script>", "<i>"):
            self.assertNotIn(raw, res.text)
        self.assertIn("&lt;script&gt;", res.text)

    def test_missing_and_out_of_range(self):
        self.assertEqual(self.app.request("GET", "/tasks/9/print").status, 404)
        self.assertEqual(self.app.request("GET", f"/tasks/{'9' * 5000}/print").status, 400)

    def test_lone_surrogate(self):
        self.assertEqual(self.page(description="\ud800").status, 200)

    def test_links_and_trailing_punctuation(self):
        a = "https://example.com/a"
        self.assertEqual(linkify(f"(see {a})."), f"(see {link(a)}).")
        self.assertEqual(linkify(f"[{a}], ok"), f"[{link(a)}], ok")
        wiki = "http://example.com/A_(b)"
        self.assertEqual(linkify(f"({wiki})!"), f"({link(wiki)})!")

    def test_only_http_and_https(self):
        for text in ("www.example.com", "ftp://x.org", "javascript:alert(1)", "a@b.com", "https://", "http://)."):
            self.assertNotIn("<a ", linkify(text), text)

    def test_url_is_escaped(self):
        self.assertEqual(linkify("http://x.org/?a=1&b=2"), link("http://x.org/?a=1&amp;b=2"))
        self.assertNotIn('"onclick', linkify('http://x.org/"onclick="x'))


if __name__ == "__main__":
    unittest.main()
