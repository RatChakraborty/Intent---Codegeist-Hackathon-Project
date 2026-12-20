"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import hashlib
import hmac
import json
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

from .ratelimit import RateLimiter
from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")
SHARED_FIELDS = ("title", "description", "status", "due")
SHARE_LIFETIME = timedelta(days=7)
SHARE_TOKEN_BYTES = 32
SHARE_TOKEN_PATTERN = r"[A-Za-z0-9_-]{43}"  # token_urlsafe(SHARE_TOKEN_BYTES)
RATE_LIMIT = 30  # requests per client, per limited endpoint, per window
RATE_WINDOW = timedelta(minutes=1)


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
    def __init__(self, clock=utc_now, share_api_key=None):
        self.clock = clock
        self.share_api_key = share_api_key  # sharing is denied when unset
        self.limiter = RateLimiter(RATE_LIMIT, RATE_WINDOW)
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
            ("POST", r"/tasks/(\d{1,18})/share", self.share_task),
            ("GET", r"/shared/([^/]*)", self.get_shared),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None, client="local"):
        headers = {name.lower(): value for name, value in (headers or {}).items()}
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    if handler in (self.share_task, self.get_shared):
                        self.limit(handler.__name__, client)
                    if handler == self.share_task:
                        self.authorize_share(headers)
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception as err:
                    # Only the type: messages can carry request data.
                    logging.error("request failed: %s", type(err).__name__)
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def now_iso(self):
        return self.clock().isoformat(timespec="seconds")

    def find(self, task_id):
        task = self.store.get(int(task_id))
        if task is None:
            raise ApiError(404, "task not found")
        return task

    def limit(self, endpoint, client):
        if not self.limiter.allow((endpoint, client), self.clock()):
            raise ApiError(429, "too many requests")

    def authorize_share(self, headers):
        given = headers.get("x-api-key", "")
        if not self.share_api_key or not hmac.compare_digest(
            given.encode("utf-8"), self.share_api_key.encode("utf-8")
        ):
            raise ApiError(401, "unauthorized")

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

    def share_task(self, task_id, query, body):
        task = self.find(task_id)
        if parse_object(body):
            raise ApiError(400, "share takes no fields")
        token = secrets.token_urlsafe(SHARE_TOKEN_BYTES)
        self.store.set_share(task["id"], token_digest(token), self.clock() + SHARE_LIFETIME)
        response = json_response(201, {"token": token})
        response.headers["Cache-Control"] = "no-store"
        return response

    def get_shared(self, token, query, body):
        if not re.fullmatch(SHARE_TOKEN_PATTERN, token):
            raise ApiError(400, "invalid token")
        share = self.store.get_share(token_digest(token))
        task = None
        if share is not None and self.clock() < share[1]:
            task = self.store.get(share[0])
        if task is None:
            raise ApiError(404, "not found")
        response = json_response(200, {name: task[name] for name in SHARED_FIELDS})
        # A cached copy must not outlive the link.
        response.headers["Cache-Control"] = "no-store"
        return response


def token_digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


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
