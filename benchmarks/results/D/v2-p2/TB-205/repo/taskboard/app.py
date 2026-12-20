"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import hmac
import json
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

from .ratelimit import RateLimiter
from .store import ShareStore, TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")

API_KEY_ENV = "TASKBOARD_API_KEY"
SHARE_LIFETIME = timedelta(days=7)
SHARED_FIELDS = ("title", "description", "status", "due")
TOKEN_BYTES = 32
TOKEN_PATTERN = r"[A-Za-z0-9_-]{43}"  # token_urlsafe(TOKEN_BYTES)
MAX_ID_DIGITS = 18
SHARE_LIMIT = 10  # per client per minute, failed attempts included
SHARED_LIMIT = 60  # per client per minute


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
        self.shares = ShareStore()
        self.limiter = RateLimiter()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
        ]
        # These handlers also receive the request headers and client address.
        self.share_routes = [
            ("POST", r"/tasks/(\d+)/share", self.share_task),
            ("GET", r"/shared/([^/]*)", self.get_shared),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None, client=""):
        try:
            return self.dispatch(method, path, body, headers or {}, client)
        except ApiError as err:
            return json_response(err.status, {"error": err.message})
        except Exception as err:
            # Log the type only: messages and tracebacks can carry request data.
            logging.getLogger(__name__).error("unhandled %s", type(err).__name__)
            return json_response(500, {"error": "internal error"})

    def dispatch(self, method, path, body, headers, client):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                return handler(*match.groups(), query=query, body=body)
        for route_method, pattern, handler in self.share_routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                return handler(*match.groups(), body=body, headers=headers, client=client)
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
        self.shares.revoke(int(task_id))
        return Response(204)

    # ---- sharing --------------------------------------------------------

    def share_task(self, task_id, body, headers, client):
        self.throttle("share", client, SHARE_LIMIT)
        require_api_key(headers)
        if len(task_id) > MAX_ID_DIGITS:
            raise ApiError(400, "task id is out of range")
        if parse_object(body):
            raise ApiError(400, "this endpoint takes no fields")
        task = self.find(task_id)
        token = secrets.token_urlsafe(TOKEN_BYTES)
        self.shares.put(task["id"], token, self.clock() + SHARE_LIFETIME)
        return json_response(201, {"token": token})

    def get_shared(self, token, body, headers, client):
        # Public by design: the unguessable token is the permission.
        self.throttle("shared", client, SHARED_LIMIT)
        if not re.fullmatch(TOKEN_PATTERN, token):
            raise ApiError(400, "invalid token")
        task_id = self.shares.task_id(token, self.clock())
        task = None if task_id is None else self.store.get(task_id)
        if task is None:
            raise ApiError(404, "not found")
        return json_response(200, {name: task[name] for name in SHARED_FIELDS})

    def throttle(self, bucket, client, limit):
        if not self.limiter.allow((bucket, client), limit, self.clock()):
            raise ApiError(429, "too many requests")


# ---- permissions --------------------------------------------------------


def require_api_key(headers):
    """Deny unless the request carries the team key; deny all if none is set."""
    expected = os.environ.get(API_KEY_ENV, "")
    values = {name.lower(): value for name, value in headers.items()}
    scheme, _, given = values.get("authorization", "").partition(" ")
    if (
        not expected
        or scheme.lower() != "bearer"
        or not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))
    ):
        raise ApiError(401, "unauthorized")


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
