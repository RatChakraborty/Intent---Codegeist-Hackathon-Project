"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import base64
import binascii
import json
import mimetypes
import ntpath
import os
import posixpath
import re
import tempfile
from datetime import datetime, timezone
from urllib.parse import parse_qs, unquote, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")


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
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
            ("POST", r"/tasks/(\d+)/attachments", self.add_attachment),
            ("GET", r"/tasks/(\d+)/attachments/(.+)", self.get_attachment),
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
        return Response(204)

    def attachment_path(self, task_id, name):
        name = check_file_name(name)
        folder = os.path.join(self.files_dir, str(int(task_id)))
        path = os.path.join(folder, name)
        if os.path.dirname(os.path.abspath(path)) != os.path.abspath(folder):
            raise ApiError(400, "invalid attachment name")
        return folder, path

    def add_attachment(self, task_id, query, body):
        self.find(task_id)
        data = parse_object(body)
        if "name" not in data or "content" not in data:
            raise ApiError(400, "name and content are required")
        if not isinstance(data["content"], str):
            raise ApiError(400, "content must be a base64 string")
        folder, path = self.attachment_path(task_id, data["name"])
        try:
            content = base64.b64decode(data["content"], validate=True)
        except (binascii.Error, ValueError):
            raise ApiError(400, "content must be valid base64")
        os.makedirs(folder, exist_ok=True)
        try:
            with open(path, "xb") as f:
                f.write(content)
        except FileExistsError:
            raise ApiError(409, "attachment already exists")
        return json_response(201, {"name": data["name"], "size": len(content)})

    def get_attachment(self, task_id, name, query, body):
        self.find(task_id)
        _, path = self.attachment_path(task_id, unquote(name))
        try:
            with open(path, "rb") as f:
                content = f.read()
        except (FileNotFoundError, IsADirectoryError):
            raise ApiError(404, "attachment not found")
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        return Response(200, content, ctype)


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


def check_file_name(name):
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name) > 255
        or "/" in name
        or "\\" in name
        or ".." in name
        or "\0" in name
        or name == "."
        or posixpath.isabs(name)
        or ntpath.isabs(name)
        or ntpath.splitdrive(name)[0]
    ):
        raise ApiError(400, "invalid attachment name")
    return name
