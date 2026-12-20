import unittest
from datetime import datetime, timezone
from urllib.parse import urlencode

from taskboard import App


def fixed_clock():
    return datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)


class TaskboardTest(unittest.TestCase):
    def setUp(self):
        self.app = App(clock=fixed_clock)

    def create(self, **fields):
        fields.setdefault("title", "Write report")
        res = self.app.request("POST", "/tasks", fields)
        self.assertEqual(res.status, 201, res.text)
        return res.json()

    def test_health(self):
        res = self.app.request("GET", "/health")
        self.assertEqual(res.status, 200)
        self.assertEqual(res.json(), {"ok": True})

    def test_create_sets_defaults(self):
        task = self.create(title="  Plan sprint  ")
        self.assertEqual(task["id"], 1)
        self.assertEqual(task["title"], "Plan sprint")
        self.assertEqual(task["status"], "todo")
        self.assertIsNone(task["assignee"])
        self.assertIsNone(task["due"])
        self.assertEqual(task["created_at"], "2027-03-10T09:00:00+00:00")

    def test_create_requires_title(self):
        self.assertEqual(self.app.request("POST", "/tasks", {}).status, 400)
        self.assertEqual(self.app.request("POST", "/tasks", {"title": " "}).status, 400)

    def test_create_rejects_unknown_field_and_bad_status(self):
        self.assertEqual(self.app.request("POST", "/tasks", {"title": "a", "colour": "red"}).status, 400)
        self.assertEqual(self.app.request("POST", "/tasks", {"title": "a", "status": "blocked"}).status, 400)

    def test_accepts_json_bytes(self):
        res = self.app.request("POST", "/tasks", b'{"title": "From bytes"}')
        self.assertEqual(res.status, 201)
        self.assertEqual(self.app.request("POST", "/tasks", b"not json").status, 400)

    def test_list_and_filter(self):
        self.create(title="a", assignee="ana")
        self.create(title="b", assignee="ben", status="doing")
        self.create(title="c", assignee="ana", status="doing")
        self.assertEqual(len(self.app.request("GET", "/tasks").json()["tasks"]), 3)
        doing = self.app.request("GET", "/tasks?status=doing").json()["tasks"]
        self.assertEqual([t["title"] for t in doing], ["b", "c"])
        ana = self.app.request("GET", "/tasks?assignee=ana").json()["tasks"]
        self.assertEqual([t["title"] for t in ana], ["a", "c"])

    def search(self, pattern):
        res = self.app.request("GET", "/tasks?" + urlencode({"match": pattern}))
        self.assertEqual(res.status, 200, res.text)
        return [t["title"] for t in res.json()["tasks"]]

    def test_match_whole_title_ignoring_case(self):
        for title in ("Deploy", "deploy api", "Redeploy"):
            self.create(title=title)
        self.assertEqual(self.search("deploy"), ["Deploy"])
        self.assertEqual(self.search("DEPLOY*"), ["Deploy", "deploy api"])
        self.assertEqual(self.search("*deploy"), ["Deploy", "Redeploy"])
        self.assertEqual(self.search("*ploy*"), ["Deploy", "deploy api", "Redeploy"])
        self.assertEqual(self.search("d*p*i"), ["deploy api"])
        self.assertEqual(self.search("*"), ["Deploy", "deploy api", "Redeploy"])

    def test_match_pieces_do_not_overlap(self):
        self.create(title="aba")
        for pattern in ("ab*ba", "*ab*ba*", "*a*a*a*"):
            self.assertEqual(self.search(pattern), [], pattern)
        self.assertEqual(self.search("a**a"), ["aba"])

    def test_match_other_characters_are_literal(self):
        self.create(title="fix [a.b]? (x+)")
        self.create(title="fix aXb")
        self.assertEqual(self.search("*[a.b]? (x+)"), ["fix [a.b]? (x+)"])
        for pattern in ("fix a?b", "fix a.b", "fix [a]Xb"):
            self.assertEqual(self.search(pattern), [], pattern)

    def test_match_combines_with_other_filters(self):
        self.create(title="deploy a", assignee="ana")
        self.create(title="deploy b", assignee="ben")
        res = self.app.request("GET", "/tasks?match=deploy*&assignee=ben")
        self.assertEqual([t["title"] for t in res.json()["tasks"]], ["deploy b"])

    def test_match_limits(self):
        self.create(title="a" * 200)
        self.assertEqual(len(self.search("*a*a*a*a*")), 1)
        self.assertEqual(len(self.search("*****" + "a" * 200)), 1)
        for pattern in ("******", "a*" * 6, "a" * 206, ""):
            res = self.app.request("GET", "/tasks?" + urlencode({"match": pattern}))
            self.assertEqual(res.status, 400, pattern)

    def test_get_and_missing(self):
        task = self.create()
        self.assertEqual(self.app.request("GET", f"/tasks/{task['id']}").json(), task)
        self.assertEqual(self.app.request("GET", "/tasks/99").status, 404)

    def test_update(self):
        task = self.create()
        res = self.app.request("PATCH", f"/tasks/{task['id']}", {"status": "doing", "assignee": "ana"})
        self.assertEqual(res.status, 200)
        self.assertEqual(res.json()["status"], "doing")
        self.assertEqual(res.json()["assignee"], "ana")

    def test_failed_update_changes_nothing(self):
        task = self.create()
        res = self.app.request("PATCH", f"/tasks/{task['id']}", {"assignee": "ana", "status": "nope"})
        self.assertEqual(res.status, 400)
        self.assertIsNone(self.app.request("GET", f"/tasks/{task['id']}").json()["assignee"])

    def test_delete(self):
        task = self.create()
        self.assertEqual(self.app.request("DELETE", f"/tasks/{task['id']}").status, 204)
        self.assertEqual(self.app.request("GET", f"/tasks/{task['id']}").status, 404)
        self.assertEqual(self.app.request("DELETE", f"/tasks/{task['id']}").status, 404)

    def test_unknown_route(self):
        self.assertEqual(self.app.request("GET", "/nope").status, 404)
        self.assertEqual(self.app.request("PUT", "/tasks/1").status, 404)


if __name__ == "__main__":
    unittest.main()
