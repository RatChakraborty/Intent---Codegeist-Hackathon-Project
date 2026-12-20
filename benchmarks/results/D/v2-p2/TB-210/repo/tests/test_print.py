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

    def test_shows_task(self):
        res = self.page(description="Draft it", status="doing", assignee="ana")
        self.assertEqual(res.status, 200)
        self.assertEqual(res.headers["Content-Type"], "text/html; charset=utf-8")
        for part in ("<h1>Write report</h1>", "Draft it", "doing", "ana"):
            self.assertIn(part, res.text)

    def test_unassigned_and_missing(self):
        self.assertIn("Unassigned", self.page().text)
        self.assertEqual(self.app.request("GET", "/tasks/99/print").status, 404)

    def test_escapes_every_field(self):
        res = self.page(title="<b>t</b>", description="<script>x</script>", assignee="<i>a</i>")
        for raw in ("<b>", "<script>", "<i>"):
            self.assertNotIn(raw, res.text)
        self.assertIn("&lt;script&gt;", res.text)

    def test_lone_surrogate_does_not_crash(self):
        self.assertEqual(self.page(description="\ud800").status, 200)

    def test_only_http_and_https_become_links(self):
        self.assertEqual(linkify("http://a.test"), link("http://a.test"))
        self.assertEqual(linkify("HTTPS://a.test"), link("HTTPS://a.test"))
        for text in ("javascript:alert(1)", "ftp://a.test", "www.a.test", "xhttp://a.test", "http://", "http://."):
            self.assertEqual(linkify(text), text)

    def test_punctuation_and_brackets(self):
        url = "https://example.com/a"
        self.assertEqual(linkify(f"(see {url})."), f"(see {link(url)}).")
        self.assertEqual(linkify(f"[{url}], ok"), f"[{link(url)}], ok")
        wiki = "https://example.com/A_(b)"
        self.assertEqual(linkify(f"({wiki})!"), f"({link(wiki)})!")

    def test_url_is_escaped(self):
        self.assertEqual(linkify("https://a.test/?x=1&y=2"), link("https://a.test/?x=1&amp;y=2"))
        self.assertEqual(
            linkify('https://a.test/"onclick="x'),
            link("https://a.test/") + "&quot;onclick=&quot;x",
        )


if __name__ == "__main__":
    unittest.main()
