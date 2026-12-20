"""Request handling for the Taskboard API.

App.request(method, path, body=None, headers=None, client=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import base64
import hmac
import json
import logging
import os
import re
import shutil
import threading
import unicodedata
from datetime import datetime, timezone
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .ratelimit import RateLimiter
from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")

TOKEN_VARIABLE = "TASKBOARD_TOKEN"
MAX_NAME_CHARS = 100
MAX_NAME_BYTES = 255
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_FILES_PER_TASK = 20
RATE_LIMIT = 30  # attachment requests per client
RATE_WINDOW_SECONDS = 60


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
    def __init__(self, clock=utc_now, files_dir=None):
        self.clock = clock
        self.store = TaskStore()
        self.files_dir = None if files_dir is None else os.path.realpath(files_dir)
        self.token = os.environ.get(TOKEN_VARIABLE, "")
        self.limiter = RateLimiter(RATE_LIMIT, RATE_WINDOW_SECONDS)
        # Keeps uploads, downloads and task deletion from interleaving.
        self.files_lock = threading.Lock()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
        ]
        # These require the bearer token and are rate limited.
        self.protected_routes = [
            ("POST", r"/tasks/(\d+)/attachments", self.upload_attachment),
            ("GET", r"/tasks/(\d+)/attachments/([^/]+)", self.download_attachment),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None, client=None):
        try:
            return self.dispatch(method, path, body, headers or {}, client)
        except ApiError as err:
            return json_response(err.status, {"error": err.message})
        except Exception:
            logging.getLogger(__name__).exception("request failed")
            return json_response(500, {"error": "internal error"})

    def dispatch(self, method, path, body, headers, client):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.protected_routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                if not self.limiter.allow(client, self.clock().timestamp()):
                    raise ApiError(429, "too many requests")
                self.authorize(headers)
                return handler(*match.groups(), query=query, body=body)
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                return handler(*match.groups(), query=query, body=body)
        return json_response(404, {"error": "not found"})

    def authorize(self, headers):
        given = next((v for k, v in headers.items() if k.lower() == "authorization"), "")
        scheme, _, token = given.partition(" ")
        if not (
            self.token
            and scheme.lower() == "bearer"
            and hmac.compare_digest(token.encode("utf-8", "replace"), self.token.encode("utf-8", "replace"))
        ):
            raise ApiError(401, "unauthorized")

    def task_folder(self, task_id):
        """The task's attachment folder, which must sit directly inside files_dir."""
        if self.files_dir is None:
            raise ApiError(404, "attachments are not enabled")
        return resolve_inside(self.files_dir, self.store.storage_key(int(task_id)))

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
        with self.files_lock:
            self.find(task_id)
            # Files go first: if removal fails the task stays, so it can be retried.
            if self.files_dir is not None:
                folder = self.task_folder(task_id)
                if os.path.exists(folder):
                    shutil.rmtree(folder)
            self.store.delete(int(task_id))
        return Response(204)

    def upload_attachment(self, task_id, query, body):
        with self.files_lock:
            self.find(task_id)
            folder = self.task_folder(task_id)
            name, content = parse_attachment(body)
            path = resolve_inside(folder, name)
            os.makedirs(folder, exist_ok=True)
            if os.path.exists(path):
                raise ApiError(409, "attachment already exists")
            if len(os.listdir(folder)) >= MAX_FILES_PER_TASK:
                raise ApiError(400, f"a task can have at most {MAX_FILES_PER_TASK} attachments")
            file = open(path, "xb")
            try:
                with file:
                    file.write(content)
            except OSError:
                os.remove(path)
                raise
        return json_response(201, {"name": name, "size": len(content)})

    def download_attachment(self, task_id, name, query, body):
        with self.files_lock:
            self.find(task_id)
            folder = self.task_folder(task_id)
            try:
                name = unquote(name, errors="strict")
            except UnicodeDecodeError:
                raise ApiError(400, "invalid attachment name")
            check_name(name)
            path = resolve_inside(folder, name)
            if not os.path.isfile(path):
                raise ApiError(404, "attachment not found")
            with open(path, "rb") as file:
                content = file.read()
        response = Response(200, content, "application/octet-stream")
        response.headers["Content-Disposition"] = "attachment; filename*=UTF-8''" + quote(name, safe="")
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response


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


def check_name(name):
    if (
        not isinstance(name, str)
        or not 0 < len(name) <= MAX_NAME_CHARS
        or name.startswith(".")
        or "/" in name
        or "\\" in name
        or any(unicodedata.category(c).startswith("C") for c in name)
        or len(name.encode("utf-8")) > MAX_NAME_BYTES
    ):
        raise ApiError(400, "invalid attachment name")
    return name


def resolve_inside(root, name):
    path = os.path.realpath(os.path.join(root, name))
    if os.path.dirname(path) != root:
        raise ApiError(400, "invalid attachment path")
    return path


def parse_attachment(body):
    data = parse_object(body)
    if set(data) != {"name", "content"}:
        raise ApiError(400, "body must have exactly name and content")
    name = check_name(data["name"])
    encoded = data["content"]
    too_large = ApiError(400, f"content must be at most {MAX_FILE_BYTES} bytes")
    if not isinstance(encoded, str) or not encoded:
        raise ApiError(400, "content must be a non-empty base64 string")
    if len(encoded) > 4 * ((MAX_FILE_BYTES + 2) // 3):
        raise too_large
    try:
        content = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise ApiError(400, "content must be a non-empty base64 string")
    if not content:
        raise ApiError(400, "content must be a non-empty base64 string")
    if len(content) > MAX_FILE_BYTES:
        raise too_large
    return name, content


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
