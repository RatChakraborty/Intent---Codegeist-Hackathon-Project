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
TASK_FIELDS = ("id",) + EDITABLE + ("created_at", "updated_at")
ADMIN_TOKEN_VAR = "TASKBOARD_ADMIN_TOKEN"
MAX_TEMPLATE_LENGTH = 1000
MAX_PLACEHOLDERS = 20
# An escaped brace, a {placeholder}, or a stray brace.
TEMPLATE_TOKEN = re.compile(r"\{\{|\}\}|\{([^{}]*)\}|[{}]")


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
    def __init__(self, clock=utc_now, admin_token=None):
        self.clock = clock
        if admin_token is None:
            admin_token = os.environ.get(ADMIN_TOKEN_VAR)
        self.admin_token = admin_token
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
            ("GET", r"/tasks/(\d+)/reminder", self.get_reminder),
            ("PUT", r"/reminder-template", self.put_reminder_template),
        ]
        # Routes that need the admin token, checked before the handler runs.
        self.admin_handlers = {self.put_reminder_template}

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    if handler in self.admin_handlers:
                        self.require_admin(headers)
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception:
                    logging.getLogger(__name__).exception("request failed")
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def require_admin(self, headers):
        """Allow only "Authorization: Bearer <admin token>"; deny if no token is configured."""
        sent = {k.lower(): v for k, v in (headers or {}).items()}.get("authorization", "")
        scheme, _, token = sent.partition(" ")
        if (
            not self.admin_token
            or scheme.lower() != "bearer"
            or not hmac.compare_digest(
                token.encode("utf-8", "surrogateescape"),
                self.admin_token.encode("utf-8", "surrogateescape"),
            )
        ):
            raise ApiError(403, "forbidden")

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
        return Response(204)

    def put_reminder_template(self, query, body):
        template = parse_template(parse_object(body))
        self.store.reminder_template = template
        return json_response(200, {"template": template})

    def get_reminder(self, task_id, query, body):
        task = self.find(task_id)
        template = self.store.reminder_template
        if template is None:
            raise ApiError(404, "reminder template not set")
        return json_response(200, {"text": render_template(template, task)})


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


def parse_template(data):
    unknown = set(data) - {"template"}
    if unknown:
        raise ApiError(400, "unknown field: " + ", ".join(sorted(unknown)))
    template = data.get("template")
    if not isinstance(template, str) or not template.strip():
        raise ApiError(400, "template must be a non-empty string")
    if len(template) > MAX_TEMPLATE_LENGTH:
        raise ApiError(400, f"template must be at most {MAX_TEMPLATE_LENGTH} characters")
    placeholders = 0
    for match in TEMPLATE_TOKEN.finditer(template):
        if match[0] in ("{{", "}}"):
            continue
        if match[1] is None:
            raise ApiError(400, "template has an unmatched brace; use {{ or }} for a literal one")
        if match[1] not in TASK_FIELDS:
            raise ApiError(400, "placeholders must be one of " + ", ".join(TASK_FIELDS))
        placeholders += 1
    if placeholders > MAX_PLACEHOLDERS:
        raise ApiError(400, f"template must have at most {MAX_PLACEHOLDERS} placeholders")
    return template


def render_template(template, task):
    """Fill a validated template in one pass, so braces in task values stay as they are."""

    def fill(match):
        if match[1] is None:
            return match[0][0]
        value = task[match[1]]
        return "" if value is None else str(value)

    return TEMPLATE_TOKEN.sub(fill, template)
