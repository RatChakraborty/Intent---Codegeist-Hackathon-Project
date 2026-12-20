"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import hmac
import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .store import SettingsStore, TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")
CALENDAR_FIELDS = ("url", "api_key")
MAX_URL_LENGTH = 2048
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
    def __init__(self, clock=utc_now, environ=os.environ):
        self.clock = clock
        self.environ = environ
        self.store = TaskStore()
        self.settings = SettingsStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
        ]
        # Routes that require the admin token.
        self.admin_routes = [
            ("GET", r"/settings/calendar", self.get_calendar_settings),
            ("PUT", r"/settings/calendar", self.put_calendar_settings),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route in self.routes + self.admin_routes:
            route_method, pattern, handler = route
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    if route in self.admin_routes:
                        self.require_admin(headers)
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception:
                    # No details: they could expose internals or secrets.
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def require_admin(self, headers):
        """Allow only "Authorization: Bearer <TASKBOARD_ADMIN_TOKEN>"."""
        expected = self.environ.get("TASKBOARD_ADMIN_TOKEN", "").strip()
        given = ""
        for name, value in (headers or {}).items():
            if name.lower() == "authorization":
                scheme, _, credentials = value.partition(" ")
                if scheme.lower() == "bearer":
                    given = credentials.strip()
        if not expected or not hmac.compare_digest(given.encode(), expected.encode()):
            raise ApiError(401, "unauthorized")

    def allowed_calendar_hosts(self):
        raw = self.environ.get("TASKBOARD_CALENDAR_HOSTS", "")
        return {host.strip().lower() for host in raw.split(",") if host.strip()}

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
        return self.calendar_response(self.settings.get_calendar())

    def put_calendar_settings(self, query, body):
        data = parse_object(body)
        if set(data) - set(CALENDAR_FIELDS):
            # Field names are not echoed: a misplaced key could be one.
            raise ApiError(400, "only url and api_key are accepted")
        url = validate_calendar_url(data.get("url"), self.allowed_calendar_hosts())
        api_key = validate_api_key(data.get("api_key"))
        settings = {"url": url, "api_key": api_key}
        self.settings.set_calendar(settings)
        return self.calendar_response(settings)

    def calendar_response(self, settings):
        """The public view of the settings. The API key is never returned."""
        settings = settings or {}
        return json_response(200, {"url": settings.get("url"), "api_key_set": bool(settings.get("api_key"))})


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


def is_visible_ascii(value):
    return all("!" <= char <= "~" for char in value)


def validate_calendar_url(url, allowed_hosts):
    if not isinstance(url, str) or not url:
        raise ApiError(400, "url must be a non-empty string")
    if len(url) > MAX_URL_LENGTH:
        raise ApiError(400, f"url must be at most {MAX_URL_LENGTH} characters")
    # Backslashes are read differently by different URL parsers.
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
    # The authority must be exactly the host and optional port, nothing else.
    authority = f"[{host}]" if ":" in host else host
    if parts.netloc.lower() not in (authority, f"{authority}:{port}"):
        raise ApiError(400, "url is not valid")
    return url


def validate_api_key(api_key):
    if not isinstance(api_key, str) or not api_key:
        raise ApiError(400, "api_key must be a non-empty string")
    if len(api_key) > MAX_API_KEY_LENGTH:
        raise ApiError(400, f"api_key must be at most {MAX_API_KEY_LENGTH} characters")
    if not is_visible_ascii(api_key):
        raise ApiError(400, "api_key contains invalid characters")
    return api_key
