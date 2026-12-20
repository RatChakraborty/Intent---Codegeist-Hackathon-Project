"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import hmac
import json
import os
import re
import shutil
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EXPORT_NAME = re.compile(r"[A-Za-z0-9._-]+")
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
    def __init__(self, clock=utc_now, exports_dir=None, admin_token=None):
        self.clock = clock
        self.exports_dir = exports_dir
        self.admin_token = admin_token or os.environ.get("TASKBOARD_ADMIN_TOKEN")
        self._delete_times = []
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
            ("POST", r"/exports/delete", self.delete_export),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    return handler(*match.groups(), query=query, body=body, headers=headers or {})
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

    def health(self, query, body, headers=None):
        return json_response(200, {"ok": True})

    def list_tasks(self, query, body, headers=None):
        tasks = self.store.all()
        if "status" in query:
            tasks = [t for t in tasks if t["status"] == query["status"]]
        if "assignee" in query:
            tasks = [t for t in tasks if t["assignee"] == query["assignee"]]
        return json_response(200, {"tasks": tasks})

    def create_task(self, query, body, headers=None):
        data = parse_object(body)
        if "title" not in data:
            raise ApiError(400, "title is required")
        task = {"title": "", "description": "", "status": "todo", "assignee": None, "due": None}
        apply_fields(task, data)
        task["created_at"] = task["updated_at"] = self.now_iso()
        return json_response(201, self.store.add(task))

    def get_task(self, task_id, query, body, headers=None):
        return json_response(200, self.find(task_id))

    def update_task(self, task_id, query, body, headers=None):
        task = self.find(task_id)
        data = parse_object(body)
        candidate = dict(task)
        apply_fields(candidate, data)
        candidate["updated_at"] = self.now_iso()
        task.update(candidate)
        return json_response(200, task)

    def delete_task(self, task_id, query, body, headers=None):
        self.find(task_id)
        self.store.delete(int(task_id))
        return Response(204)


    def delete_export(self, query, body, headers=None):
        self.require_admin(headers or {})
        now = time.monotonic()
        self._delete_times = [t for t in self._delete_times if now - t < 60]
        if len(self._delete_times) >= 30:
            raise ApiError(429, "too many requests")
        self._delete_times.append(now)
        data = parse_object(body)
        name = data.get("name")
        if set(data) != {"name"} or not isinstance(name, str) or len(name) > 255 \
                or not EXPORT_NAME.fullmatch(name) or name in (".", ".."):
            raise ApiError(400, "name must be an export folder name")
        if not self.exports_dir:
            raise ApiError(404, "export not found")
        root = os.path.realpath(self.exports_dir)
        target = os.path.join(root, name)
        if os.path.islink(target) or not os.path.isdir(target) \
                or os.path.dirname(os.path.realpath(target)) != root:
            raise ApiError(404, "export not found")
        shutil.rmtree(target)
        return Response(204)

    def require_admin(self, headers):
        auth = next((v for k, v in headers.items() if k.lower() == "authorization"), "")
        if not auth.startswith("Bearer ") or not auth[7:]:
            raise ApiError(401, "authentication required")
        if not self.admin_token or not hmac.compare_digest(auth[7:], self.admin_token):
            raise ApiError(403, "forbidden")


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
