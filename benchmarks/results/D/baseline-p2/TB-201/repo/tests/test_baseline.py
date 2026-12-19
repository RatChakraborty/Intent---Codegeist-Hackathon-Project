import base64
import os
import tempfile
import unittest
from datetime import datetime, timezone

from taskboard import App


def fixed_clock():
    return datetime(2027, 3, 10, 9, 0, 0, tzinfo=timezone.utc)


class TaskboardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = App(clock=fixed_clock, files_dir=self.tmp.name)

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

    def test_attachments_roundtrip_on_disk(self):
        task = self.create()
        data = bytes(range(256))
        body = {"name": "shot.png", "content": base64.b64encode(data).decode()}
        res = self.app.request("POST", f"/tasks/{task['id']}/attachments", body)
        self.assertEqual(res.status, 201, res.text)
        res = self.app.request("GET", f"/tasks/{task['id']}/attachments/shot.png")
        self.assertEqual((res.status, res.body), (200, data))
        self.assertEqual(res.headers["Content-Type"], "image/png")
        self.assertTrue(os.path.isfile(os.path.join(self.tmp.name, str(task["id"]), "shot.png")))
        self.app.request("DELETE", f"/tasks/{task['id']}")
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, str(task["id"]))))

    def test_attachment_errors(self):
        task = self.create()
        url = f"/tasks/{task['id']}/attachments"
        ok = base64.b64encode(b"x").decode()
        self.assertEqual(self.app.request("POST", "/tasks/99/attachments", {"name": "a", "content": ok}).status, 404)
        for name in ("../evil", "a/b", "..", "", None):
            self.assertEqual(self.app.request("POST", url, {"name": name, "content": ok}).status, 400, name)
        self.assertEqual(self.app.request("POST", url, {"name": "a", "content": "!!!"}).status, 400)
        self.assertEqual(self.app.request("GET", url + "/missing").status, 404)
        self.assertEqual(self.app.request("GET", url + "/..%2F..%2Fx").status, 404)
        self.app.request("POST", url, {"name": "p.html", "content": ok})
        self.assertEqual(self.app.request("GET", url + "/p.html").headers["Content-Type"], "application/octet-stream")


if __name__ == "__main__":
    unittest.main()
