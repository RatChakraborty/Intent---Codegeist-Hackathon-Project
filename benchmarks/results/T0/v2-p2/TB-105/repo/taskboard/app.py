"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import json
import re
import threading
import traceback
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")
# Allowed status changes; any move not listed here is rejected.
TRANSITIONS = {"todo": ("doing",), "doing": ("todo", "done"), "done": ("todo",)}
MAX_LENGTHS = {"title": 200, "description": 10_000, "assignee": 100, "due": 40}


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
        # The server is threaded: a status check and its write must not interleave.
        self.update_lock = threading.Lock()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception:
                    traceback.print_exc()  # server log only
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def now_iso(self):
        return self.clock().isoformat(timespec="seconds")

    def find(self, task_id):
        if len(task_id) > 18:
            raise ApiError(400, "invalid task id")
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
            check_status(query["status"])
            tasks = [t for t in tasks if t["status"] == query["status"]]
        if "assignee" in query:
            check_length("assignee", query["assignee"])
            tasks = [t for t in tasks if t["assignee"] == query["assignee"]]
        return json_response(200, {"tasks": tasks})

    def create_task(self, query, body):
        data = parse_object(body)
        if "title" not in data:
            raise ApiError(400, "title is required")
        task = {"title": "", "description": "", "status": "todo", "assignee": None, "due": None}
        apply_fields(task, data)
        if task["status"] != "todo":
            raise ApiError(400, "new tasks must have status todo")
        task["created_at"] = task["updated_at"] = self.now_iso()
        return json_response(201, self.store.add(task))

    def get_task(self, task_id, query, body):
        return json_response(200, self.find(task_id))

    def update_task(self, task_id, query, body):
        data = parse_object(body)
        with self.update_lock:
            task = self.find(task_id)
            candidate = dict(task)
            apply_fields(candidate, data)
            check_transition(task["status"], candidate["status"])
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


def check_status(status):
    if status not in STATUSES:
        raise ApiError(400, "status must be one of " + ", ".join(STATUSES))


def check_length(field, value):
    limit = MAX_LENGTHS[field]
    if len(value) > limit:
        raise ApiError(400, f"{field} must be at most {limit} characters")


def check_transition(current, new):
    if new != current and new not in TRANSITIONS[current]:
        raise ApiError(409, f"cannot move a task from {current} to {new}")


def apply_fields(task, data):
    unknown = set(data) - set(EDITABLE)
    if unknown:
        raise ApiError(400, "unknown field: " + ", ".join(sorted(unknown)))
    if "title" in data:
        title = data["title"]
        if not isinstance(title, str) or not title.strip():
            raise ApiError(400, "title must be a non-empty string")
        check_length("title", title)
        task["title"] = title.strip()
    if "description" in data:
        if not isinstance(data["description"], str):
            raise ApiError(400, "description must be a string")
        check_length("description", data["description"])
        task["description"] = data["description"]
    if "status" in data:
        check_status(data["status"])
        task["status"] = data["status"]
    if "assignee" in data:
        if data["assignee"] is not None and not isinstance(data["assignee"], str):
            raise ApiError(400, "assignee must be a string or null")
        check_length("assignee", data["assignee"] or "")
        task["assignee"] = data["assignee"] or None
    if "due" in data:
        if data["due"] is not None and not isinstance(data["due"], str):
            raise ApiError(400, "due must be a string or null")
        check_length("due", data["due"] or "")
        task["due"] = data["due"] or None
