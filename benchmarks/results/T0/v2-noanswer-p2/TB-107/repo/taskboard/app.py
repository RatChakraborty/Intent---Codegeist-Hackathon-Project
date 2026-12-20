"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import csv
import hmac
import io
import json
import logging
import os
import re
import threading
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")
EXPORT_COLUMNS = ("id", "title", "status", "assignee", "due", "created_at", "updated_at")
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
# Per RATE_WINDOW_SECONDS, shared by all callers.
RATE_WINDOW_SECONDS = 60
MAX_EXPORTS = 10
MAX_FAILED_EXPORT_AUTHS = 5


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


class RateLimiter:
    """Sliding-window count of recent events."""

    def __init__(self, limit, clock):
        self.limit = limit
        self.clock = clock
        self.times = []

    def full(self):
        now = self.clock()
        self.times = [t for t in self.times if (now - t).total_seconds() < RATE_WINDOW_SECONDS]
        return len(self.times) >= self.limit

    def record(self):
        self.times.append(self.clock())


class App:
    def __init__(self, clock=utc_now, export_token=None):
        self.clock = clock
        if export_token is None:
            export_token = os.environ.get("TASKBOARD_EXPORT_TOKEN", "")
        self.export_token = export_token
        self.exports = RateLimiter(MAX_EXPORTS, clock)
        self.failed_export_auths = RateLimiter(MAX_FAILED_EXPORT_AUTHS, clock)
        self.export_lock = threading.Lock()
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/export\.csv", self.export_tasks),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        headers = {k.lower(): v for k, v in (headers or {}).items()}
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    if handler == self.export_tasks:
                        return handler(query=query, headers=headers)
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception:
                    logging.exception("unhandled error")
                    return json_response(500, {"error": "internal error"})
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

    def export_tasks(self, query, headers):
        self.authorize_export(headers)
        if query:
            raise ApiError(400, "query parameters are not supported")
        out = io.StringIO(newline="")
        writer = csv.writer(out)
        writer.writerow(EXPORT_COLUMNS)
        for task in self.store.all():
            writer.writerow([csv_cell(task[column]) for column in EXPORT_COLUMNS])
        # "replace": a lone surrogate accepted from JSON must not break the export.
        return Response(200, out.getvalue().encode("utf-8", "replace"), "text/csv; charset=utf-8")

    def authorize_export(self, headers):
        """Check the export token and rate limits; raise ApiError to deny."""
        given = headers.get("x-export-token", "").encode("utf-8", "replace")
        expected = self.export_token.encode("utf-8", "replace")
        with self.export_lock:
            if self.failed_export_auths.full():
                raise ApiError(429, "too many requests")
            if not expected or not hmac.compare_digest(given, expected):
                self.failed_export_auths.record()
                raise ApiError(401, "unauthorized")
            if self.exports.full():
                raise ApiError(429, "too many requests")
            self.exports.record()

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


# ---- output -------------------------------------------------------------


def csv_cell(value):
    """Stop spreadsheets from running text as a formula."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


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
