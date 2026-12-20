"""Request handling for the Taskboard API.

App.request(method, path, body=None, headers=None) returns a Response. The HTTP server in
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
from .webhook import check_url, post_json, send_in_background

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")

log = logging.getLogger(__name__)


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
    def __init__(self, clock=utc_now, send=post_json, admin_token=None, webhook_hosts=None):
        self.clock = clock
        self.send = send
        if admin_token is None:
            admin_token = os.environ.get("TASKBOARD_ADMIN_TOKEN", "")
        self.admin_token = admin_token
        if webhook_hosts is None:
            webhook_hosts = os.environ.get("TASKBOARD_WEBHOOK_HOSTS", "").split(",")
        self.webhook_hosts = {h.strip().lower().rstrip(".") for h in webhook_hosts} - {""}
        self.webhook_url = None
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
            ("PUT", r"/webhook", self.set_webhook),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    if handler == self.set_webhook:
                        self.require_admin(headers)
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception as err:
                    log.error("request failed: %s", type(err).__name__)
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def require_admin(self, headers):
        """Deny unless a token is configured and X-Admin-Token matches it."""
        given = {k.lower(): v for k, v in (headers or {}).items()}.get("x-admin-token", "")
        if not self.admin_token or not hmac.compare_digest(
                given.encode("utf-8"), self.admin_token.encode("utf-8")):
            raise ApiError(401, "not authorized")

    def notify_done(self, task):
        if self.webhook_url:
            send_in_background(self.send, self.webhook_url, dict(task))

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
        task = self.store.add(task)
        if task["status"] == "done":
            self.notify_done(task)
        return json_response(201, task)

    def get_task(self, task_id, query, body):
        return json_response(200, self.find(task_id))

    def update_task(self, task_id, query, body):
        task = self.find(task_id)
        data = parse_object(body)
        candidate = dict(task)
        apply_fields(candidate, data)
        candidate["updated_at"] = self.now_iso()
        became_done = task["status"] != "done" and candidate["status"] == "done"
        task.update(candidate)
        if became_done:
            self.notify_done(task)
        return json_response(200, task)

    def delete_task(self, task_id, query, body):
        self.find(task_id)
        self.store.delete(int(task_id))
        return Response(204)

    def set_webhook(self, query, body):
        data = parse_object(body)
        if set(data) != {"url"}:
            raise ApiError(400, "body must have only a url field")
        try:
            check_url(data["url"], self.webhook_hosts)
        except (ValueError, OSError):
            raise ApiError(400, "url is not an allowed webhook destination")
        self.webhook_url = data["url"]
        return json_response(200, {"url": self.webhook_url})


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
