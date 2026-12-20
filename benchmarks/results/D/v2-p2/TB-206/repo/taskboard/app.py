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

from .store import CalendarSettingsStore, TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")

CALENDAR_PATH = "/settings/calendar"
CALENDAR_FIELDS = ("url", "api_key")
MAX_SETTINGS_BODY = 8192
MAX_URL_LENGTH = 2048
# At least 8, so that showing the last 4 never reveals most of a key.
MIN_API_KEY_LENGTH = 8
MAX_API_KEY_LENGTH = 512
VISIBLE_ASCII = r"[!-~]+"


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
        """Settings left as None are read from the environment."""
        self.clock = clock
        self.store = TaskStore()
        self.calendar = CalendarSettingsStore()
        if admin_token is None:
            admin_token = os.environ.get("TASKBOARD_ADMIN_TOKEN", "")
        if calendar_hosts is None:
            calendar_hosts = os.environ.get("TASKBOARD_CALENDAR_HOSTS", "").split(",")
        self.admin_token = admin_token.strip()
        self.calendar_hosts = frozenset(h.strip().lower() for h in calendar_hosts if h.strip())
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
            ("GET", CALENDAR_PATH, self.admin_only(self.get_calendar)),
            ("PUT", CALENDAR_PATH, self.admin_only(self.put_calendar)),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    if parts.path == CALENDAR_PATH:
                        return handler(query=query, body=body, headers=headers)
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception as err:
                    # Type only: messages and tracebacks can carry request data.
                    logging.error("unhandled %s", type(err).__name__)
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def admin_only(self, handler):
        def guarded(query, body, headers):
            if not self.is_admin(headers):
                raise ApiError(401, "unauthorized")
            return handler(query=query, body=body)

        return guarded

    def is_admin(self, headers):
        if not self.admin_token:
            return False
        for name, value in (headers or {}).items():
            if name.lower() == "authorization":
                scheme, _, token = value.partition(" ")
                return scheme.lower() == "bearer" and hmac.compare_digest(
                    token.strip().encode("utf-8", "surrogatepass"),
                    self.admin_token.encode("utf-8", "surrogatepass"),
                )
        return False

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
        return json_response(200, calendar_view(self.calendar.get()))

    def put_calendar(self, query, body):
        if isinstance(body, (bytes, str)) and len(body) > MAX_SETTINGS_BODY:
            raise ApiError(400, "body is too large")
        data = parse_object(body)
        # Field names are not echoed: a misplaced key must not reach a response.
        if set(data) - set(CALENDAR_FIELDS):
            raise ApiError(400, "unknown field")
        url = check_calendar_url(data.get("url"), self.calendar_hosts)
        api_key = check_api_key(data.get("api_key"))
        self.calendar.set(url, api_key)
        return json_response(200, calendar_view(self.calendar.get()))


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


def calendar_view(settings):
    """The only form in which calendar settings leave the app."""
    if settings is None:
        return {"url": None, "api_key_last4": None}
    return {"url": settings["url"], "api_key_last4": settings["api_key"][-4:]}


def check_calendar_url(url, allowed_hosts):
    if not isinstance(url, str) or not url:
        raise ApiError(400, "url must be a non-empty string")
    if len(url) > MAX_URL_LENGTH:
        raise ApiError(400, f"url must be at most {MAX_URL_LENGTH} characters")
    # urlsplit silently drops some characters, and URL parsers disagree on backslashes.
    if not re.fullmatch(VISIBLE_ASCII, url) or "\\" in url:
        raise ApiError(400, "url contains invalid characters")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise ApiError(400, "url is not valid")
    if parts.scheme != "https":
        raise ApiError(400, "url must use https")
    if "@" in parts.netloc:
        raise ApiError(400, "url must not contain credentials")
    if port == 0 or parts.hostname not in allowed_hosts:
        raise ApiError(400, "url host is not allowed")
    return url


def check_api_key(api_key):
    if (
        not isinstance(api_key, str)
        or not MIN_API_KEY_LENGTH <= len(api_key) <= MAX_API_KEY_LENGTH
        or not re.fullmatch(VISIBLE_ASCII, api_key)
    ):
        raise ApiError(
            400,
            f"api_key must be {MIN_API_KEY_LENGTH} to {MAX_API_KEY_LENGTH} "
            "printable ASCII characters without spaces",
        )
    return api_key
