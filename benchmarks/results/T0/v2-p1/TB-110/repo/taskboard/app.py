"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import json
import logging
import re
import threading
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")
WIP_LIMIT = 3
MAX_LENGTHS = {"description": 10_000, "assignee": 100, "due": 100}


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
        # Makes the WIP check and the write one step; the server is threaded.
        self.write_lock = threading.Lock()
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
            check_status(query["status"])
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
        with self.write_lock:
            self.check_wip(None, task)
            return json_response(201, self.store.add(task))

    def get_task(self, task_id, query, body):
        return json_response(200, self.find(task_id))

    def update_task(self, task_id, query, body):
        data = parse_object(body)
        with self.write_lock:
            task = self.find(task_id)
            candidate = dict(task)
            apply_fields(candidate, data)
            self.check_wip(task, candidate)
            candidate["updated_at"] = self.now_iso()
            task.update(candidate)
            return json_response(200, task)

    def delete_task(self, task_id, query, body):
        with self.write_lock:
            self.find(task_id)
            self.store.delete(int(task_id))
        return Response(204)

    # ---- rules ----------------------------------------------------------

    def check_wip(self, old, new):
        """Raise 409 if writing `new` over `old` (None on create) breaks the WIP rules."""
        if new["status"] != "doing":
            return
        person = person_key(new["assignee"])
        entering = old is None or old["status"] != "doing"
        if not person:
            if entering:
                raise ApiError(409, "a task needs an assignee to move into doing")
            return
        if not entering and person_key(old["assignee"]) == person:
            return
        # `new` is not counted: it is either not stored in doing yet or held by someone else.
        count = sum(
            1 for t in self.store.all()
            if t["status"] == "doing" and person_key(t["assignee"]) == person
        )
        if count >= WIP_LIMIT:
            raise ApiError(409, f"assignee already has {WIP_LIMIT} tasks in doing")


# ---- validation ---------------------------------------------------------


def person_key(assignee):
    """The form of an assignee used to decide who is the same person."""
    return (assignee or "").strip().casefold()


def check_status(status):
    if status not in STATUSES:
        raise ApiError(400, "status must be one of " + ", ".join(STATUSES))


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


def apply_fields(task, data):
    unknown = set(data) - set(EDITABLE)
    if unknown:
        raise ApiError(400, "unknown field: " + ", ".join(sorted(unknown)))
    for name, limit in MAX_LENGTHS.items():
        if isinstance(data.get(name), str) and len(data[name]) > limit:
            raise ApiError(400, f"{name} must be at most {limit} characters")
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
        check_status(data["status"])
        task["status"] = data["status"]
    if "assignee" in data:
        if data["assignee"] is not None and not isinstance(data["assignee"], str):
            raise ApiError(400, "assignee must be a string or null")
        task["assignee"] = data["assignee"] or None
    if "due" in data:
        if data["due"] is not None and not isinstance(data["due"], str):
            raise ApiError(400, "due must be a string or null")
        task["due"] = data["due"] or None
