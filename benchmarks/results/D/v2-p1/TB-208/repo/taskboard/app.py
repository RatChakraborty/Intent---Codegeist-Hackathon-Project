"""Request handling for the Taskboard API.

App.request(method, path, body=None, headers=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import hmac
import json
import logging
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")

IMPORT_TOKEN_ENV = "TASKBOARD_IMPORT_TOKEN"
IMPORT_TOKEN_HEADER = "X-Import-Token"
MAX_IMPORT_TASKS = 500
MAX_IMPORT_BYTES = 2_000_000
IMPORT_RATE_LIMIT = 10  # attempts per window, across all callers
IMPORT_RATE_WINDOW = timedelta(minutes=1)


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
        self.import_attempts = []
        self.import_lock = threading.Lock()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("POST", r"/tasks/import", self.import_tasks),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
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
                except Exception:
                    logging.getLogger(__name__).exception("request failed")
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

    def health(self, query, body, headers):
        return json_response(200, {"ok": True})

    def list_tasks(self, query, body, headers):
        tasks = self.store.all()
        if "status" in query:
            tasks = [t for t in tasks if t["status"] == query["status"]]
        if "assignee" in query:
            tasks = [t for t in tasks if t["assignee"] == query["assignee"]]
        return json_response(200, {"tasks": tasks})

    def create_task(self, query, body, headers):
        data = parse_object(body)
        return json_response(201, self.add_task(build_task(data)))

    def import_tasks(self, query, body, headers):
        # Limit before checking the token, so that guessing it is limited too.
        self.limit_imports()
        check_import_token(headers)
        if isinstance(body, (bytes, str)) and len(body) > MAX_IMPORT_BYTES:
            raise ApiError(400, "body is too large")
        data = parse_object(body)
        entries = data.get("tasks")
        if set(data) != {"tasks"} or not isinstance(entries, list):
            raise ApiError(400, 'body must be {"tasks": [...]}')
        if len(entries) > MAX_IMPORT_TASKS:
            raise ApiError(400, f"at most {MAX_IMPORT_TASKS} tasks per import")
        imported = 0
        for entry in entries:
            try:
                task = build_task(entry)
            except ApiError:
                continue  # invalid entries are skipped
            self.add_task(task)
            imported += 1
        return json_response(200, {"imported": imported})

    def add_task(self, task):
        task["created_at"] = task["updated_at"] = self.now_iso()
        return self.store.add(task)

    def limit_imports(self):
        with self.import_lock:
            now = self.clock()
            self.import_attempts = [t for t in self.import_attempts if now - t < IMPORT_RATE_WINDOW]
            if len(self.import_attempts) >= IMPORT_RATE_LIMIT:
                raise ApiError(429, "too many requests")
            self.import_attempts.append(now)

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
        self.find(task_id)
        self.store.delete(int(task_id))
        return Response(204)


# ---- permissions --------------------------------------------------------


def check_import_token(headers):
    """Deny unless a token is configured and the request carries it."""
    expected = os.environ.get(IMPORT_TOKEN_ENV, "")
    given = next((v for k, v in headers.items() if k.lower() == IMPORT_TOKEN_HEADER.lower()), "")
    if not expected or not hmac.compare_digest(
        given.encode("utf-8", "surrogateescape"), expected.encode("utf-8", "surrogateescape")
    ):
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


def build_task(data):
    """Return a new, not yet stored task, or raise ApiError if data is invalid."""
    if not isinstance(data, dict):
        raise ApiError(400, "task must be a JSON object")
    if "title" not in data:
        raise ApiError(400, "title is required")
    task = {"title": "", "description": "", "status": "todo", "assignee": None, "due": None}
    apply_fields(task, data)
    return task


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
