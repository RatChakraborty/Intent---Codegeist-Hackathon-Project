"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import hmac
import json
import logging
import os
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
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
    def __init__(self, clock=utc_now, token=None):
        self.clock = clock
        # Required for delete, restore and the deleted list. Unset means deny.
        self.token = os.environ.get("TASKBOARD_TOKEN") if token is None else token
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
            ("POST", r"/tasks/(\d+)/restore", self.restore_task),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        parts = urlsplit(path)
        # A repeated "deleted" is joined so that it fails validation.
        query = {
            k: ",".join(v) if k == "deleted" else v[-1]
            for k, v in parse_qs(parts.query, keep_blank_values=True).items()
        }
        headers = {k.lower(): v for k, v in (headers or {}).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    return handler(*match.groups(), query=query, body=body, headers=headers)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception:
                    logging.getLogger(__name__).exception("request failed")
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def now_iso(self):
        return self.clock().isoformat(timespec="seconds")

    def authorize(self, headers):
        """Deny unless a token is configured and the caller presents it."""
        scheme, _, given = headers.get("authorization", "").partition(" ")
        if not (
            self.token
            and self.token.strip()
            and scheme.lower() == "bearer"
            and hmac.compare_digest(given.encode(), self.token.encode())
        ):
            raise ApiError(403, "forbidden")

    def lookup(self, task_id):
        task = self.store.get(int(task_id))
        if task is None:
            raise ApiError(404, "task not found")
        return task

    def find(self, task_id):
        """Return a task that exists and has not been deleted."""
        task = self.lookup(task_id)
        if self.store.is_deleted(task["id"]):
            raise ApiError(410, "task deleted")
        return task

    # ---- handlers -------------------------------------------------------

    def health(self, query, body, headers):
        return json_response(200, {"ok": True})

    def list_tasks(self, query, body, headers):
        if "deleted" in query:
            self.authorize(headers)
            if query["deleted"] != "true":
                raise ApiError(400, "deleted must be true")
        tasks = self.store.all(deleted="deleted" in query)
        if "status" in query:
            tasks = [t for t in tasks if t["status"] == query["status"]]
        if "assignee" in query:
            tasks = [t for t in tasks if t["assignee"] == query["assignee"]]
        return json_response(200, {"tasks": tasks})

    def create_task(self, query, body, headers):
        data = parse_object(body)
        if "title" not in data:
            raise ApiError(400, "title is required")
        task = {"title": "", "description": "", "status": "todo", "assignee": None, "due": None}
        apply_fields(task, data)
        task["created_at"] = task["updated_at"] = self.now_iso()
        return json_response(201, self.store.add(task))

    def get_task(self, task_id, query, body, headers):
        return json_response(200, self.find(task_id))

    def update_task(self, task_id, query, body, headers):
        task = self.find(task_id)
        data = parse_object(body)
        candidate = dict(task)
        apply_fields(candidate, data)
        candidate["updated_at"] = self.now_iso()
        task.update(candidate)
        return json_response(200, task)

    def delete_task(self, task_id, query, body, headers):
        self.authorize(headers)
        self.store.delete(self.find(task_id)["id"])
        return Response(204)

    def restore_task(self, task_id, query, body, headers):
        self.authorize(headers)
        task = self.lookup(task_id)
        if not self.store.is_deleted(task["id"]):
            raise ApiError(409, "task is not deleted")
        self.store.restore(task["id"])
        return json_response(200, task)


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
