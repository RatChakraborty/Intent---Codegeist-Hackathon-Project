import unittest

from tests.test_baseline import TaskboardTest as Base


class OverdueTest(Base):
    def test_overdue_flag(self):
        # clock is fixed at 2027-03-10
        self.assertTrue(self.create(due="2027-03-09")["overdue"])
        self.assertFalse(self.create(due="2027-03-10")["overdue"])
        self.assertFalse(self.create(due="2027-03-11")["overdue"])
        self.assertFalse(self.create()["overdue"])
        self.assertFalse(self.create(due="2027-03-01", status="done")["overdue"])
        self.assertFalse(self.create(due="garbage")["overdue"])

    def test_overdue_on_all_endpoints(self):
        t = self.create(due="2020-01-01")
        self.assertTrue(self.app.request("GET", "/tasks/%d" % t["id"]).json()["overdue"])
        self.assertTrue(self.app.request("GET", "/tasks").json()["tasks"][0]["overdue"])
        res = self.app.request("PATCH", "/tasks/%d" % t["id"], {"status": "done"})
        self.assertFalse(res.json()["overdue"])
        res = self.app.request("PATCH", "/tasks/%d" % t["id"], {"status": "todo", "due": "2030-01-01"})
        self.assertFalse(res.json()["overdue"])


del Base
