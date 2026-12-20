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

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")
CALENDAR_FIELDS = ("url", "api_key")
MAX_URL_LENGTH = 2048
# The minimum keeps the 4 characters we show from being most of the key.
MIN_API_KEY_LENGTH = 8
MAX_API_KEY_LENGTH = 512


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
    def __init__(self, clock=utc_now, env=None):
        env = os.environ if env is None else env
        self.clock = clock
        self.admin_token = env.get("TASKBOARD_ADMIN_TOKEN", "")
        hosts = env.get("TASKBOARD_CALENDAR_HOSTS", "").split(",")
        self.calendar_hosts = frozenset(h.strip().lower() for h in hosts if h.strip())
        self.calendar_settings = {"url": None, "api_key": None}
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
        ]
        # Routes that need the admin token.
        self.admin_routes = [
            ("GET", r"/settings/calendar", self.get_calendar_settings),
            ("PUT", r"/settings/calendar", self.put_calendar_settings),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes + self.admin_routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    if (route_method, pattern, handler) in self.admin_routes:
                        self.require_admin(headers)
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception as err:
                    # Type only: messages and tracebacks can carry request data.
                    logging.getLogger(__name__).error("request failed: %s", type(err).__name__)
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def require_admin(self, headers):
        """Deny unless the request has "Authorization: Bearer <admin token>"."""
        sent = ""
        for name, value in (headers or {}).items():
            if name.lower() == "authorization":
                sent = value
        scheme, _, token = sent.partition(" ")
        if (
            not self.admin_token
            or scheme.lower() != "bearer"
            or not hmac.compare_digest(token.encode(), self.admin_token.encode())
        ):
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

    def get_calendar_settings(self, query, body):
        return json_response(200, public_calendar_settings(self.calendar_settings))

    def put_calendar_settings(self, query, body):
        data = parse_object(body)
        self.calendar_settings = validate_calendar_settings(data, self.calendar_hosts)
        return json_response(200, public_calendar_settings(self.calendar_settings))


def public_calendar_settings(settings):
    """The only form of the settings that may leave the app: no full API key."""
    key = settings["api_key"]
    return {"url": settings["url"], "api_key_last4": key[-4:] if key else None}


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


def is_visible_ascii(value):
    return all("!" <= char <= "~" for char in value)


def validate_calendar_settings(data, allowed_hosts):
    if set(data) - set(CALENDAR_FIELDS):
        # Names are not echoed: a mistyped request could put the key in one.
        raise ApiError(400, "only url and api_key are allowed")
    for field in CALENDAR_FIELDS:
        if not isinstance(data.get(field), str):
            raise ApiError(400, field + " is required and must be a string")
    url, key = data["url"], data["api_key"]
    if not MIN_API_KEY_LENGTH <= len(key) <= MAX_API_KEY_LENGTH or not is_visible_ascii(key):
        raise ApiError(
            400,
            f"api_key must be {MIN_API_KEY_LENGTH} to {MAX_API_KEY_LENGTH} "
            "printable ASCII characters without spaces",
        )
    validate_calendar_url(url, allowed_hosts)
    if key in url:
        raise ApiError(400, "url must not contain the api_key")
    return {"url": url, "api_key": key}


def validate_calendar_url(url, allowed_hosts):
    if len(url) > MAX_URL_LENGTH:
        raise ApiError(400, f"url must be at most {MAX_URL_LENGTH} characters")
    # URL parsers disagree on whitespace, control characters and backslashes.
    if not is_visible_ascii(url) or "\\" in url:
        raise ApiError(400, "url is not valid")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise ApiError(400, "url is not valid")
    if parts.scheme != "https":
        raise ApiError(400, "url must use https")
    if "@" in parts.netloc:
        raise ApiError(400, "url must not contain credentials")
    if not re.fullmatch(r"([A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\])(:[0-9]*)?", parts.netloc) or port == 0:
        raise ApiError(400, "url is not valid")
    if parts.hostname not in allowed_hosts:
        raise ApiError(400, "url host is not allowed")
