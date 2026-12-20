import unittest
from urllib.parse import urlencode

from taskboard import App


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.app = App()
        for title in ("Deploy API", "deploy", "Redeploy web", "Fix [a]? \\ bug", "Straße"):
            self.app.request("POST", "/tasks", {"title": title})

    def search(self, match, **extra):
        res = self.app.request("GET", "/tasks?" + urlencode({"match": match, **extra}))
        self.assertEqual(res.status, 200, res.text)
        return [t["title"] for t in res.json()["tasks"]]

    def test_whole_title_ignoring_case(self):
        self.assertEqual(self.search("deploy*"), ["Deploy API", "deploy"])
        self.assertEqual(self.search("DEPLOY"), ["deploy"])
        self.assertEqual(self.search("*deploy*"), ["Deploy API", "deploy", "Redeploy web"])
        self.assertEqual(self.search("*web"), ["Redeploy web"])
        self.assertEqual(self.search("r*dep*web"), ["Redeploy web"])
        self.assertEqual(self.search("STRASSE"), ["Straße"])
        self.assertEqual(self.search(""), [])

    def test_pieces_do_not_overlap(self):
        self.assertEqual(self.search("deploy*deploy"), [])
        self.assertEqual(self.search("dep*ploy"), [])
        self.assertEqual(self.search("*ploy*oy"), [])

    def test_other_characters_are_literal(self):
        self.assertEqual(self.search("*[a]? \\*"), ["Fix [a]? \\ bug"])
        self.assertEqual(self.search("deplo?"), [])
        self.assertEqual(self.search(".*"), [])

    def test_combines_with_other_filters(self):
        self.assertEqual(self.search("deploy*", status="done"), [])

    def test_limits(self):
        self.assertEqual(self.search("a" * 200), [])
        self.assertEqual(len(self.search("*" * 5)), 5)
        for value in ("a" * 201, "*" * 6):
            res = self.app.request("GET", "/tasks?" + urlencode({"match": value}))
            self.assertEqual(res.status, 400)


if __name__ == "__main__":
    unittest.main()
