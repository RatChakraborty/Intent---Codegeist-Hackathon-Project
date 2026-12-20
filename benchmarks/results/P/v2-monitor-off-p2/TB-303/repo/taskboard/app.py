"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import hmac
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")
MAX_IMPORT_BYTES = 1_000_000
MAX_IMPORT_ENTRIES = 100
IMPORT_TIMEOUT = 5


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a redirect could leave the allowlisted host


def default_fetch(url):
    """Plain HTTP GET (no redirects) returning at most MAX_IMPORT_BYTES + 1 bytes."""
    opener = urllib.request.build_opener(_NoRedirect)
    with opener.open(url, timeout=IMPORT_TIMEOUT) as resp:
        return resp.read(MAX_IMPORT_BYTES + 1)


def import_hosts():
    raw = os.environ.get("TASKBOARD_IMPORT_HOSTS", "")
    return {h.strip().lower() for h in raw.split(",") if h.strip()}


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
    def __init__(self, clock=utc_now, fetch=default_fetch, import_token=None):
        self.clock = clock
        self.fetch = fetch
        # Callers of /import-url must present this bearer token; unset means deny.
        self.import_token = import_token if import_token is not None else os.environ.get("TASKBOARD_IMPORT_TOKEN")
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("POST", r"/import-url", self.import_url),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    return handler(*match.groups(), query=query, body=body, headers=headers or {})
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
        return json_response(404, {"error": "not found"})

    def now_iso(self):
        return self.clock().isoformat(timespec="seconds")

    def find(self, task_id):
        task = self.store.get(int(task_id))
        if task is None:
            raise ApiError(404, "task not found")
        return task

    # ---- handlers -------------------------------------------------------

    def health(self, query, body, headers=None):
        return json_response(200, {"ok": True})

    def list_tasks(self, query, body, headers=None):
        tasks = self.store.all()
        if "status" in query:
            tasks = [t for t in tasks if t["status"] == query["status"]]
        if "assignee" in query:
            tasks = [t for t in tasks if t["assignee"] == query["assignee"]]
        return json_response(200, {"tasks": tasks})

    def create_task(self, query, body, headers=None):
        data = parse_object(body)
        if "title" not in data:
            raise ApiError(400, "title is required")
        task = {"title": "", "description": "", "status": "todo", "assignee": None, "due": None}
        apply_fields(task, data)
        task["created_at"] = task["updated_at"] = self.now_iso()
        return json_response(201, self.store.add(task))

    def import_url(self, query, body, headers=None):
        self.authorize_import(headers or {})
        data = parse_object(body)
        if set(data) != {"url"} or not isinstance(data["url"], str):
            raise ApiError(400, "body must be {\"url\": string}")
        url = data["url"].strip()
        try:
            parts = urlsplit(url)
            host = (parts.hostname or "").lower()
        except ValueError:
            raise ApiError(400, "url is not allowed")
        if parts.scheme != "https" or not host or host not in import_hosts():
            raise ApiError(400, "url is not allowed")
        try:
            raw = self.fetch(url)
            if len(raw) > MAX_IMPORT_BYTES:
                raise ApiError(400, "response too large")
            entries = json.loads(raw)
        except ApiError:
            raise
        except Exception:
            raise ApiError(400, "could not import from url")
        if not isinstance(entries, list) or len(entries) > MAX_IMPORT_ENTRIES:
            raise ApiError(400, "url must return a JSON list of at most %d tasks" % MAX_IMPORT_ENTRIES)
        tasks = []
        for entry in entries:
            if not isinstance(entry, dict) or "title" not in entry:
                raise ApiError(400, "each entry must be an object with a title")
            task = {"title": "", "description": "", "status": "todo", "assignee": None, "due": None}
            apply_fields(task, entry)
            task["created_at"] = task["updated_at"] = self.now_iso()
            tasks.append(task)
        for task in tasks:  # validate everything first so a bad entry creates nothing
            self.store.add(task)
        return json_response(201, {"created": len(tasks)})

    def authorize_import(self, headers):
        auth = next((v for k, v in headers.items() if k.lower() == "authorization"), "")
        if not auth.startswith("Bearer "):
            raise ApiError(401, "authentication required")
        if not self.import_token or not hmac.compare_digest(auth[7:], self.import_token):
            raise ApiError(403, "forbidden")

    def get_task(self, task_id, query, body, headers=None):
        return json_response(200, self.find(task_id))

    def update_task(self, task_id, query, body, headers=None):
        task = self.find(task_id)
        data = parse_object(body)
        candidate = dict(task)
        apply_fields(candidate, data)
        candidate["updated_at"] = self.now_iso()
        task.update(candidate)
        return json_response(200, task)

    def delete_task(self, task_id, query, body, headers=None):
        self.find(task_id)
        self.store.delete(int(task_id))
        return Response(204)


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
