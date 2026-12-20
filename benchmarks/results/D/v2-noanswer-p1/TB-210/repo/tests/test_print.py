import unittest

from taskboard import App
from taskboard.pages import linkify


def link(url):
    return f'<a href="{url}">{url}</a>'


class PrintPageTest(unittest.TestCase):
    def setUp(self):
        self.app = App()

    def page(self, **fields):
        fields.setdefault("title", "Write report")
        task = self.app.request("POST", "/tasks", fields).json()
        return self.app.request("GET", f"/tasks/{task['id']}/print")

    def test_page_shows_fields(self):
        res = self.page(description="Draft it", status="doing", assignee="ana")
        self.assertEqual(res.status, 200)
        self.assertEqual(res.headers["Content-Type"], "text/html; charset=utf-8")
        for part in ("<h1>Write report</h1>", "Status: doing", "Assignee: ana", ">Draft it</div>"):
            self.assertIn(part, res.text)

    def test_unassigned(self):
        self.assertIn("Assignee: Unassigned", self.page().text)

    def test_all_fields_are_escaped(self):
        bad = "<script>x</script>"
        res = self.page(title=bad, description=bad, assignee=bad)
        self.assertNotIn("<script>", res.text)
        self.assertEqual(res.text.count("&lt;script&gt;"), 4)

    def test_links_exclude_trailing_punctuation(self):
        self.assertEqual(
            linkify("See (http://a.example/x), https://b.example."),
            f"See ({link('http://a.example/x')}), {link('https://b.example')}.",
        )

    def test_link_is_escaped(self):
        self.assertEqual(linkify("https://a.example/?a=1&b=2"), link("https://a.example/?a=1&amp;b=2"))
        self.assertEqual(
            linkify('https://a.example/"onclick="x'),
            link("https://a.example/") + "&quot;onclick=&quot;x",
        )

    def test_other_text_is_not_linked(self):
        for text in ("javascript:alert(1)", "ftp://a.example", "www.a.example", "http://", "xhttp://a.example"):
            self.assertNotIn("<a ", linkify(text), text)

    def test_line_breaks_are_kept_and_wrapped(self):
        res = self.page(description="one\n\ntwo")
        self.assertIn(">one\n\ntwo</div>", res.text)
        self.assertIn("white-space: pre-wrap", res.text)
        self.assertIn("overflow-wrap: anywhere", res.text)

    def test_unencodable_character_does_not_fail(self):
        self.assertEqual(self.page(description="a\ud800b").status, 200)

    def test_missing_and_invalid_id(self):
        self.assertEqual(self.app.request("GET", "/tasks/99/print").status, 404)
        self.assertEqual(self.app.request("GET", f"/tasks/{'9' * 5000}/print").status, 400)


if __name__ == "__main__":
    unittest.main()
