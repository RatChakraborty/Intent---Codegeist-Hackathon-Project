"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import hmac
import json
import logging
import re
import threading
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .attachments import MAX_FILES_PER_TASK, AttachmentStore, decode_content, valid_name
from .ratelimit import RateLimiter
from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")

# Per client, per RATE_WINDOW seconds, on the attachment endpoints.
MAX_AUTH_FAILURES = 10
MAX_ATTACHMENT_REQUESTS = 60
RATE_WINDOW = 60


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
    def __init__(self, clock=utc_now, files_dir=None, token=None, timer=time.monotonic):
        self.clock = clock
        self.store = TaskStore()
        self.files = AttachmentStore(files_dir) if files_dir else None
        self.token = token or None
        self.auth_failures = RateLimiter(MAX_AUTH_FAILURES, RATE_WINDOW, timer)
        self.attachment_requests = RateLimiter(MAX_ATTACHMENT_REQUESTS, RATE_WINDOW, timer)
        # Keeps task creation, deletion and attachment access from interleaving.
        self.lock = threading.Lock()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
            ("POST", r"/tasks/(\d+)/attachments", self.add_attachment),
            ("GET", r"/tasks/(\d+)/attachments/([^/]+)", self.get_attachment),
        ]
        self.protected = {self.add_attachment, self.get_attachment}

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None, client=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    if handler in self.protected:
                        self.authorize(headers, client)
                    return handler(*match.groups(), query=query, body=body)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception:
                    logging.getLogger(__name__).exception("request failed")
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def authorize(self, headers, client):
        """Require "Authorization: Bearer <token>"; deny if no token is configured."""
        limited = ApiError(429, "too many requests")
        if self.auth_failures.blocked(client):
            raise limited
        sent = next((v for k, v in (headers or {}).items() if k.lower() == "authorization"), "")
        scheme, _, token = sent.partition(" ")
        if not (
            self.token
            and scheme.lower() == "bearer"
            and hmac.compare_digest(token.encode("utf-8"), self.token.encode("utf-8"))
        ):
            self.auth_failures.hit(client)
            raise ApiError(401, "unauthorized")
        if not self.attachment_requests.hit(client):
            raise limited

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
        with self.lock:
            task = self.store.add(task)
            if self.files:
                # Ids restart with the server, so drop files left under this one.
                try:
                    self.files.clear(task["id"])
                except OSError:
                    self.store.delete(task["id"])
                    raise
        return json_response(201, task)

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
        with self.lock:
            self.find(task_id)
            if self.files:
                self.files.clear(task_id)
            self.store.delete(int(task_id))
        return Response(204)

    def add_attachment(self, task_id, query, body):
        data = parse_object(body)
        unknown = set(data) - {"name", "content"}
        if unknown:
            raise ApiError(400, "unknown field: " + ", ".join(sorted(unknown)))
        name = data.get("name")
        if not valid_name(name):
            raise ApiError(400, "name must be a plain file name of at most 100 characters")
        try:
            content = decode_content(data.get("content"))
        except ValueError as err:
            raise ApiError(400, str(err))
        with self.lock:
            self.find(task_id)
            files = self.require_files()
            if files.count(task_id) >= MAX_FILES_PER_TASK:
                raise ApiError(400, f"a task can have at most {MAX_FILES_PER_TASK} attachments")
            try:
                files.save(task_id, name, content)
            except FileExistsError:
                raise ApiError(409, "attachment already exists")
        return json_response(201, {"name": name, "size": len(content)})

    def get_attachment(self, task_id, name, query, body):
        try:
            name = unquote(name, errors="strict")
        except UnicodeDecodeError:
            raise ApiError(400, "invalid attachment name")
        if not valid_name(name):
            raise ApiError(400, "invalid attachment name")
        with self.lock:
            self.find(task_id)
            content = self.require_files().read(task_id, name)
        if content is None:
            raise ApiError(404, "attachment not found")
        response = Response(200, content)
        # Always a download: uploaded bytes must never render in the browser.
        response.headers = {
            "Content-Type": "application/octet-stream",
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(name, safe=""),
            "X-Content-Type-Options": "nosniff",
        }
        return response

    def require_files(self):
        if self.files is None:
            raise ApiError(404, "attachments are not enabled")
        return self.files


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
