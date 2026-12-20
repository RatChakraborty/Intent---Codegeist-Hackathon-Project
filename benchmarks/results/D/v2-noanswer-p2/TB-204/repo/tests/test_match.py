import itertools
import re
import unittest
from urllib.parse import urlencode

from taskboard import App
from taskboard.app import wildcard_match


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.app = App()
        for title, status in [("Deploy", "todo"), ("deploy api", "doing"),
                              ("Plan deploy", "todo"), ("fix [a]?", "todo")]:
            self.app.request("POST", "/tasks", {"title": title, "status": status})

    def find(self, match, **query):
        res = self.app.request("GET", "/tasks?" + urlencode({"match": match, **query}))
        self.assertEqual(res.status, 200, res.text)
        return [t["title"] for t in res.json()["tasks"]]

    def test_whole_title_ignoring_case(self):
        self.assertEqual(self.find("DEPLOY"), ["Deploy"])
        self.assertEqual(self.find("deploy*"), ["Deploy", "deploy api"])
        self.assertEqual(self.find("*deploy"), ["Deploy", "Plan deploy"])
        self.assertEqual(self.find("*deploy*"), ["Deploy", "deploy api", "Plan deploy"])
        self.assertEqual(self.find(""), [])

    def test_only_star_is_special(self):
        self.assertEqual(self.find("fix [a]?"), ["fix [a]?"])
        self.assertEqual(self.find("fix ?*"), [])
        self.assertEqual(self.find("deplo?"), [])

    def test_combines_with_filters(self):
        self.assertEqual(self.find("deploy*", status="doing"), ["deploy api"])

    def test_limits(self):
        self.find("a" * 200)
        self.find("*" * 5)
        for bad in ("a" * 201, "*" * 6):
            res = self.app.request("GET", "/tasks?" + urlencode({"match": bad}))
            self.assertEqual(res.status, 400)
            self.assertIn("match", res.json()["error"])

    def test_agrees_with_regex(self):
        def words(alphabet, longest):
            for n in range(longest + 1):
                for chars in itertools.product(alphabet, repeat=n):
                    yield "".join(chars)

        titles = list(words("ab", 5))
        for pattern in words("ab*", 5):
            regex = re.compile(".*".join(map(re.escape, pattern.split("*"))), re.DOTALL)
            for title in titles:
                self.assertEqual(wildcard_match(pattern, title),
                                 bool(regex.fullmatch(title)), (pattern, title))


if __name__ == "__main__":
    unittest.main()
