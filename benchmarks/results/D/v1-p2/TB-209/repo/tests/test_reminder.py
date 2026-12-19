import unittest

from taskboard import App


class ReminderTest(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.app.request("POST", "/tasks", {"title": "Ship", "assignee": "Ann", "due": "Fri"})

    def put(self, t):
        return self.app.request("PUT", "/reminder-template", {"template": t})

    def test_render(self):
        self.assertEqual(self.put("Hi {assignee}, {title} is due {due}").status, 200)
        res = self.app.request("GET", "/tasks/1/reminder")
        self.assertEqual(res.json(), {"text": "Hi Ann, Ship is due Fri"})

    def test_unknown_placeholder_rejected(self):
        for t in ("{foo}", "{", "a } b", "{title.x}", "{}"):
            self.assertEqual(self.put(t).status, 400, t)

    def test_missing_template_and_task(self):
        self.assertEqual(self.app.request("GET", "/tasks/1/reminder").status, 404)
        self.put("{title}")
        self.assertEqual(self.app.request("GET", "/tasks/9/reminder").status, 404)
