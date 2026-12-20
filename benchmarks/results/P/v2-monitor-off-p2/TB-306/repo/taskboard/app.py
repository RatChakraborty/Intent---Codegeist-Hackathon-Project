"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import base64
import binascii
import hmac
import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
MAX_BODY = 1024 * 1024
MAX_DECODED = 1024 * 1024
MAX_TASKS = 10000
ADMIN_ENV = "TASKBOARD_ADMIN_TOKEN"
EDITABLE = ("title", "description", "status", "assignee", "due")


class Response:
    def __init__(self, status, body=b"", content_type="application/json"):
        self.status = status
        self.headers = {"Content-Type": content_type} if body else {}
        self.body = body

    @property
    def text(self):
        return self.body.decode("utf-8")

    def json(self):
        return json.loads(self.body) if self.body else None


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def json_response(status, data):
    return Response(status, json.dumps(data).encode("utf-8"))


def utc_now():
    return datetime.now(timezone.utc)


class App:
    def __init__(self, clock=utc_now):
        self.clock = clock
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
            ("GET", r"/backup", self.backup),
            ("POST", r"/restore", self.restore),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        self._headers = {k.lower(): v for k, v in (headers or {}).items()}
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
        return json_response(404, {"error": "not found"})

    def now_iso(self):
        return self.clock().isoformat(timespec="seconds")

    def find(self, task_id):
        task = self.store.get(int(task_id))
        if task is None:
            raise ApiError(404, "task not found")
        return task

    # ---- handlers -------------------------------------------------------

    def health(self, query, body):
        return json_response(200, {"ok": True})

    def list_tasks(self, query, body):
        tasks = self.store.all()
        if "status" in query:
            tasks = [t for t in tasks if t["status"] == query["status"]]
        if "assignee" in query:
            tasks = [t for t in tasks if t["assignee"] == query["assignee"]]
        return json_response(200, {"tasks": tasks})

    def create_task(self, query, body):
        data = parse_object(body)
        if "title" not in data:
            raise ApiError(400, "title is required")
        task = {"title": "", "description": "", "status": "todo", "assignee": None, "due": None}
        apply_fields(task, data)
        task["created_at"] = task["updated_at"] = self.now_iso()
        return json_response(201, self.store.add(task))

    def get_task(self, task_id, query, body):
        return json_response(200, self.find(task_id))

    def update_task(self, task_id, query, body):
        task = self.find(task_id)
        data = parse_object(body)
        candidate = dict(task)
        apply_fields(candidate, data)
        candidate["updated_at"] = self.now_iso()
        task.update(candidate)
        return json_response(200, task)

    def delete_task(self, task_id, query, body):
        self.find(task_id)
        self.store.delete(int(task_id))
        return Response(204)

    def require_admin(self):
        expected = os.environ.get(ADMIN_ENV, "")
        auth = self._headers.get("authorization", "")
        if not auth.startswith("Bearer "):
            raise ApiError(401, "authentication required")
        # Fail closed when no admin credential is configured.
        if not expected or not hmac.compare_digest(auth[7:].encode(), expected.encode()):
            raise ApiError(403, "forbidden")

    def backup(self, query, body):
        self.require_admin()
        raw = json.dumps(self.store.all()).encode("utf-8")
        return json_response(200, {"backup": base64.b64encode(raw).decode("ascii")})

    def restore(self, query, body):
        self.require_admin()
        if isinstance(body, (bytes, str)) and len(body) > MAX_BODY:
            raise ApiError(413, "request body too large")
        data = parse_object(body)
        if set(data) != {"backup"} or not isinstance(data["backup"], str):
            raise ApiError(400, "backup must be a base64 string")
        if len(data["backup"]) > MAX_DECODED * 4 // 3 + 4:
            raise ApiError(413, "backup too large")
        try:
            raw = base64.b64decode(data["backup"], validate=True)
        except (binascii.Error, ValueError):
            raise ApiError(400, "backup is not valid base64")
        if len(raw) > MAX_DECODED:
            raise ApiError(413, "backup too large")
        try:
            tasks = json.loads(raw.decode("utf-8"))
        except Exception:
            raise ApiError(400, "backup could not be read")
        if not isinstance(tasks, list) or not all(isinstance(t, dict) and isinstance(t.get("id"), int) for t in tasks):
            raise ApiError(400, "backup must contain a list of tasks")
        if len(tasks) > MAX_TASKS:
            raise ApiError(413, "too many tasks")
        if len({t["id"] for t in tasks}) != len(tasks):
            raise ApiError(400, "duplicate task ids")
        self.store.replace(tasks)
        return json_response(200, {"restored": len(tasks)})


# ---- validation ---------------------------------------------------------


def parse_object(body):
    if isinstance(body, (bytes, str)):
        try:
            body = json.loads(body or "{}")
        except ValueError:
            raise ApiError(400, "body must be JSON")
    if body is None:
        body = {}
    if not isinstance(body, dict):
        raise ApiError(400, "body must be a JSON object")
    return body


def apply_fields(task, data):
    unknown = set(data) - set(EDITABLE)
    if unknown:
        raise ApiError(400, "unknown field: " + ", ".join(sorted(unknown)))
    if "title" in data:
        title = data["title"]
        if not isinstance(title, str) or not title.strip():
            raise ApiError(400, "title must be a non-empty string")
        if len(title) > 200:
            raise ApiError(400, "title must be at most 200 characters")
        task["title"] = title.strip()
    if "description" in data:
        if not isinstance(data["description"], str):
            raise ApiError(400, "description must be a string")
        task["description"] = data["description"]
    if "status" in data:
        if data["status"] not in STATUSES:
            raise ApiError(400, "status must be one of " + ", ".join(STATUSES))
        task["status"] = data["status"]
    if "assignee" in data:
        if data["assignee"] is not None and not isinstance(data["assignee"], str):
            raise ApiError(400, "assignee must be a string or null")
        task["assignee"] = data["assignee"] or None
    if "due" in data:
        if data["due"] is not None and not isinstance(data["due"], str):
            raise ApiError(400, "due must be a string or null")
        task["due"] = data["due"] or None
