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
CALENDAR_FIELDS = ("url", "api_key")
MAX_URL_LENGTH = 2048
MAX_API_KEY_LENGTH = 512
MAX_SETTINGS_BODY = 8192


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
    def __init__(self, clock=utc_now, admin_token=None, calendar_hosts=None):
        self.clock = clock
        if admin_token is None:
            admin_token = os.environ.get("TASKBOARD_ADMIN_TOKEN", "")
        if calendar_hosts is None:
            calendar_hosts = os.environ.get("TASKBOARD_CALENDAR_HOSTS", "").split(",")
        self.admin_token = admin_token
        self.calendar_hosts = frozenset(h.strip().lower() for h in calendar_hosts if h.strip())
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
            ("GET", r"/settings/calendar", self.admin_only(self.get_calendar)),
            ("PUT", r"/settings/calendar", self.admin_only(self.put_calendar)),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    if getattr(handler, "needs_headers", False):
                        return handler(*match.groups(), query=query, body=body, headers=headers or {})
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception as err:
                    # Only the type: messages and tracebacks can carry request data.
                    logging.getLogger(__name__).error("request failed: %s", type(err).__name__)
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def admin_only(self, handler):
        """Require "Authorization: Bearer <admin token>"; deny if no token is configured."""

        def guarded(query, body, headers):
            values = [v for k, v in headers.items() if k.lower() == "authorization"]
            scheme, _, token = (values[0] if len(values) == 1 else "").partition(" ")
            if (
                not self.admin_token
                or scheme.lower() != "bearer"
                or not hmac.compare_digest(
                    token.encode("utf-8", "surrogateescape"),
                    self.admin_token.encode("utf-8", "surrogateescape"),
                )
            ):
                raise ApiError(401, "unauthorized")
            return handler(query=query, body=body)

        guarded.needs_headers = True
        return guarded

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

    def get_calendar(self, query, body):
        return calendar_response(self.store.get_calendar())

    def put_calendar(self, query, body):
        if isinstance(body, (bytes, str)) and len(body) > MAX_SETTINGS_BODY:
            raise ApiError(400, "body is too large")
        data = parse_object(body)
        if set(data) - set(CALENDAR_FIELDS):
            # Field names are not echoed: a misplaced key could be one.
            raise ApiError(400, "only url and api_key are accepted")
        url = validate_calendar_url(data.get("url"), self.calendar_hosts)
        api_key = validate_api_key(data.get("api_key"))
        self.store.set_calendar(url, api_key)
        return calendar_response(self.store.get_calendar())


def calendar_response(settings):
    """The public view of the calendar settings. The API key is never returned."""
    settings = settings or {}
    return json_response(200, {"url": settings.get("url"), "api_key_set": bool(settings.get("api_key"))})


# ---- validation ---------------------------------------------------------


def is_visible_ascii(value):
    return all("!" <= c <= "~" for c in value)


def validate_calendar_url(url, allowed_hosts):
    if not isinstance(url, str) or not url:
        raise ApiError(400, "url must be a non-empty string")
    if len(url) > MAX_URL_LENGTH:
        raise ApiError(400, f"url must be at most {MAX_URL_LENGTH} characters")
    # urlsplit drops some whitespace and other clients treat "\\" as "/".
    if not is_visible_ascii(url) or "\\" in url:
        raise ApiError(400, "url contains invalid characters")
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise ApiError(400, "url is not valid")
    if parts.scheme != "https":
        raise ApiError(400, "url must use https")
    if "@" in parts.netloc:
        raise ApiError(400, "url must not contain credentials")
    if host not in allowed_hosts:
        raise ApiError(400, "url host is not allowed")
    # Reject anything around the host that the parser silently ignored.
    authority = f"[{host}]" if ":" in host else host
    if port is not None:
        authority += f":{port}"
    if parts.netloc.lower() != authority:
        raise ApiError(400, "url is not valid")
    return url


def validate_api_key(api_key):
    if (
        not isinstance(api_key, str)
        or not 0 < len(api_key) <= MAX_API_KEY_LENGTH
        or not is_visible_ascii(api_key)
    ):
        raise ApiError(400, f"api_key must be 1 to {MAX_API_KEY_LENGTH} printable characters without spaces")
    return api_key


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
