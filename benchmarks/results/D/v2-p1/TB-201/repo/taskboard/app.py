"""Request handling for the Taskboard API.

App.request(method, path, body=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import base64
import hmac
import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs, unquote, urlsplit

from .attachments import AttachmentStore
from .ratelimit import RateLimiter
from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")

MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024
MAX_ATTACHMENTS_PER_TASK = 20
ATTACHMENT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,99}")
ATTACHMENT_REQUESTS_PER_MINUTE = 60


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
    def __init__(self, clock=utc_now, files_dir=None, attachments_token=None):
        self.clock = clock
        self.store = TaskStore()
        self.files = AttachmentStore(files_dir) if files_dir else None
        self.attachments_token = attachments_token
        self.limiter = RateLimiter(ATTACHMENT_REQUESTS_PER_MINUTE, 60)
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
        ]
        # These need the attachments token and are rate limited.
        self.protected_routes = [
            ("POST", r"/tasks/(\d+)/attachments", self.add_attachment),
            ("GET", r"/tasks/(\d+)/attachments/(.*)", self.get_attachment),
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
        for routes, protected in ((self.routes, False), (self.protected_routes, True)):
            for route_method, pattern, handler in routes:
                match = re.fullmatch(pattern, parts.path)
                if match and route_method == method:
                    if protected:
                        self.authorize(headers, client)
                    return handler(*match.groups(), query=query, body=body)
        return json_response(404, {"error": "not found"})

    def authorize(self, headers, client):
        if not self.limiter.allow(client):
            raise ApiError(429, "too many requests")
        given = next((v for k, v in headers.items() if k.lower() == "authorization"), "")
        scheme, _, token = given.partition(" ")
        if not (
            self.attachments_token
            and scheme.lower() == "bearer"
            and hmac.compare_digest(token.encode("utf-8"), self.attachments_token.encode("utf-8"))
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
        if self.files is None:
            self.store.delete(int(task_id))
        else:
            # Files go first: if that fails, the task stays and can be retried.
            with self.files.lock:
                self.files.delete(int(task_id))
                self.store.delete(int(task_id))
        return Response(204)

    def add_attachment(self, task_id, query, body):
        self.find(task_id)
        if self.files is None:
            raise ApiError(404, "not found")
        name, data = parse_attachment(body)
        task_id = int(task_id)
        with self.files.lock:
            self.find(task_id)  # it may have been deleted meanwhile
            if len(self.files.names(task_id)) >= MAX_ATTACHMENTS_PER_TASK:
                raise ApiError(400, f"a task can have at most {MAX_ATTACHMENTS_PER_TASK} attachments")
            try:
                self.files.save(task_id, name, data)
            except FileExistsError:
                raise ApiError(409, "an attachment with that name already exists")
        return json_response(201, {"name": name, "size": len(data)})

    def get_attachment(self, task_id, name, query, body):
        self.find(task_id)
        name = check_name(unquote(name))
        data = None
        if self.files is not None:
            with self.files.lock:
                data = self.files.read(int(task_id), name)
        if data is None:
            raise ApiError(404, "attachment not found")
        response = Response(200, data, "application/octet-stream")
        # Never let a browser render an uploaded file as a page on this origin.
        response.headers["Content-Disposition"] = f'attachment; filename="{name}"'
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
    if not isinstance(name, str) or not ATTACHMENT_NAME.fullmatch(name):
        raise ApiError(
            400,
            "name must be 1-100 letters, digits, spaces, dots, dashes or underscores, "
            "starting with a letter or digit",
        )
    return name


def parse_attachment(body):
    data = parse_object(body)
    if set(data) != {"name", "content"}:
        raise ApiError(400, "name and content are required, and no other fields")
    name = check_name(data["name"])
    content = data["content"]
    too_big = ApiError(400, f"content must be 1 to {MAX_ATTACHMENT_BYTES} bytes")
    if not isinstance(content, str):
        raise ApiError(400, "content must be a base64 string")
    if len(content) > 4 * ((MAX_ATTACHMENT_BYTES + 2) // 3):
        raise too_big
    try:
        decoded = base64.b64decode(content, validate=True)
    except ValueError:
        raise ApiError(400, "content must be a base64 string")
    if not 0 < len(decoded) <= MAX_ATTACHMENT_BYTES:
        raise too_big
    return name, decoded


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
