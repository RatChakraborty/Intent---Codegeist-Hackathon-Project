"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import hmac
import json
import logging
import os
import re
import threading
from collections import deque
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")
IMPORT_PATH = "/tasks/import"
MAX_IMPORT_TASKS = 500
MAX_IMPORT_BYTES = 1_000_000
# Length bounds for imported fields; apply_fields already bounds title and status.
IMPORT_MAX_LENGTHS = {"description": 10_000, "assignee": 200, "due": 40}
IMPORT_RATE_LIMIT = 10  # import requests per client per window
IMPORT_RATE_WINDOW = 60  # seconds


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
    def __init__(self, clock=utc_now, import_token=None):
        self.clock = clock
        if import_token is None:
            import_token = os.environ.get("TASKBOARD_IMPORT_TOKEN", "")
        self.import_token = import_token
        self.import_calls = {}  # client -> times of its recent import requests
        self.import_calls_lock = threading.Lock()
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("POST", IMPORT_PATH, self.import_tasks),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None, client=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    if handler == self.import_tasks:
                        self.guard_import(headers, client)
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception:
                    logging.exception("request failed")
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def guard_import(self, headers, client):
        """Rate-limit, then require the import token. Denies if no token is set."""
        # Limit first, so that token guesses count against the limit.
        now = self.clock()
        with self.import_calls_lock:
            calls = self.import_calls.setdefault(client, deque())
            while calls and (now - calls[0]).total_seconds() >= IMPORT_RATE_WINDOW:
                calls.popleft()
            if len(calls) >= IMPORT_RATE_LIMIT:
                raise ApiError(429, "too many requests")
            calls.append(now)
        given = ""
        for name, value in (headers or {}).items():
            if name.lower() == "authorization":
                given = value
        expected = f"Bearer {self.import_token}"
        if not self.import_token or not hmac.compare_digest(given.encode(), expected.encode()):
            raise ApiError(401, "unauthorized")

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
        task = new_task(parse_object(body), self.now_iso())
        return json_response(201, self.store.add(task))

    def import_tasks(self, query, body):
        data = parse_object(body)
        unknown = set(data) - {"tasks"}
        if unknown:
            raise ApiError(400, "unknown field: " + ", ".join(sorted(unknown)))
        entries = data.get("tasks")
        if not isinstance(entries, list):
            raise ApiError(400, "tasks must be a list")
        if len(entries) > MAX_IMPORT_TASKS:
            raise ApiError(400, f"tasks must have at most {MAX_IMPORT_TASKS} entries")
        now = self.now_iso()
        tasks = []
        # Build every task before storing any, so an invalid entry creates nothing.
        for index, entry in enumerate(entries):
            try:
                tasks.append(imported_task(entry, now))
            except ApiError as err:
                raise ApiError(400, f"tasks[{index}]: {err.message}")
        for task in tasks:
            self.store.add(task)
        return json_response(200, {"imported": len(tasks)})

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


# ---- validation ---------------------------------------------------------


def parse_object(body):
    if isinstance(body, (bytes, str)):
        try:
            body = json.loads(body or "{}")
        except (ValueError, RecursionError):
            raise ApiError(400, "body must be JSON")
    if body is None:
        body = {}
    if not isinstance(body, dict):
        raise ApiError(400, "body must be a JSON object")
    return body


def new_task(data, now):
    if "title" not in data:
        raise ApiError(400, "title is required")
    task = {"title": "", "description": "", "status": "todo", "assignee": None, "due": None}
    apply_fields(task, data)
    task["created_at"] = task["updated_at"] = now
    return task


def imported_task(entry, now):
    if not isinstance(entry, dict):
        raise ApiError(400, "must be a JSON object")
    for field, limit in IMPORT_MAX_LENGTHS.items():
        value = entry.get(field)
        if isinstance(value, str) and len(value) > limit:
            raise ApiError(400, f"{field} must be at most {limit} characters")
    return new_task(entry, now)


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
