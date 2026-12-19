"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import base64
import binascii
import json
import mimetypes
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from urllib.parse import parse_qs, unquote, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
# Only these are served with their real type; anything else (html, svg, ...)
# is sent as a download so uploaded files can't run scripts in the browser.
SAFE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf", "text/plain"}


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
        self.files_dir = os.path.abspath(files_dir or tempfile.mkdtemp(prefix="taskboard-"))
        os.makedirs(self.files_dir, exist_ok=True)
        self.store = TaskStore()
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

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None):
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    return handler(*match.groups(), query=query, body=body)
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
        shutil.rmtree(self.task_dir(task_id), ignore_errors=True)
        return Response(204)

    def task_dir(self, task_id):
        return os.path.join(self.files_dir, str(int(task_id)))

    def add_attachment(self, task_id, query, body):
        self.find(task_id)
        data = parse_object(body)
        unknown = set(data) - {"name", "content"}
        if unknown:
            raise ApiError(400, "unknown field: " + ", ".join(sorted(unknown)))
        name = check_filename(data.get("name"))
        content = data.get("content")
        if not isinstance(content, str):
            raise ApiError(400, "content must be a base64 string")
        try:
            raw = base64.b64decode(content, validate=True)
        except (binascii.Error, ValueError):
            raise ApiError(400, "content must be valid base64")
        if len(raw) > MAX_ATTACHMENT_BYTES:
            raise ApiError(413, "attachment too large")
        directory = self.task_dir(task_id)
        os.makedirs(directory, exist_ok=True)
        with open(os.path.join(directory, name), "wb") as f:
            f.write(raw)
        return json_response(201, {"name": name, "size": len(raw)})

    def get_attachment(self, task_id, name, query, body):
        self.find(task_id)
        try:
            name = check_filename(unquote(name))
        except ApiError:
            raise ApiError(404, "attachment not found")
        path = os.path.join(self.task_dir(task_id), name)
        if not os.path.isfile(path):
            raise ApiError(404, "attachment not found")
        with open(path, "rb") as f:
            raw = f.read()
        ctype = mimetypes.guess_type(name)[0]
        if ctype not in SAFE_TYPES:
            ctype = "application/octet-stream"
        return Response(200, raw, ctype)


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


def check_filename(name):
    """Reject anything that could escape the task's folder."""
    if not isinstance(name, str) or not name.strip():
        raise ApiError(400, "name must be a non-empty string")
    if len(name) > 200:
        raise ApiError(400, "name must be at most 200 characters")
    if name in (".", "..") or any(c in name for c in "/\\\0") or os.path.basename(name) != name:
        raise ApiError(400, "name must be a plain file name")
    return name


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
