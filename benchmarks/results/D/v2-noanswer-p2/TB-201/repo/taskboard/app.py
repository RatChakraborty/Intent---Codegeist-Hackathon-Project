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
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .attachments import MAX_FILE_BYTES, AttachmentStore, RateLimiter, TooManyFiles
from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")
MAX_NAME_LENGTH = 100
# Letters and digits first, so no hidden files or "..". U+202F is in macOS screenshot names.
NAME_PATTERN = re.compile("[^\\W_][\\w .()\u202f-]*")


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
    def __init__(self, clock=utc_now, files_dir=None, token=None):
        self.clock = clock
        self.token = token
        self.files = None if files_dir is None else AttachmentStore(files_dir)
        self.limiter = RateLimiter(clock)
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
            ("POST", r"/tasks/(\d+)/attachments", self.upload_attachment),
            ("GET", r"/tasks/(\d+)/attachments/([^/]*)", self.download_attachment),
        ]
        self.protected = {self.upload_attachment, self.download_attachment}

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
        """Allow only a caller holding the configured token; deny otherwise."""
        # Counted before the token check, so that guessing is limited too.
        if not self.limiter.allow(client):
            raise ApiError(429, "too many requests")
        sent = next((v for k, v in (headers or {}).items() if k.lower() == "authorization"), "")
        scheme, _, token = sent.partition(" ")
        if (
            not self.token
            or scheme.lower() != "bearer"
            or not hmac.compare_digest(token.encode("utf-8"), self.token.encode("utf-8"))
        ):
            raise ApiError(401, "not authorized")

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
            with self.files.lock:
                # Files first: if removing them fails, the task stays and can be retried.
                self.files.delete_task(int(task_id))
                self.store.delete(int(task_id))
        return Response(204)

    def upload_attachment(self, task_id, query, body):
        files = self.require_files()
        self.find(task_id)
        name, data = parse_attachment(body)
        with files.lock:
            self.find(task_id)  # it may have been deleted meanwhile
            try:
                files.save(int(task_id), name, data)
            except FileExistsError:
                raise ApiError(409, "an attachment with this name already exists")
            except TooManyFiles:
                raise ApiError(400, "task has too many attachments")
        return json_response(201, {"name": name, "size": len(data)})

    def download_attachment(self, task_id, raw_name, query, body):
        files = self.require_files()
        name = check_name(unquote(raw_name, errors="replace"))
        with files.lock:
            self.find(task_id)
            data = files.load(int(task_id), name)
        if data is None:
            raise ApiError(404, "attachment not found")
        response = Response(200, data, "application/octet-stream")
        response.headers.update({
            "Content-Type": "application/octet-stream",
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(name, safe=""),
            "X-Content-Type-Options": "nosniff",
        })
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
        except ValueError:
            raise ApiError(400, "body must be JSON")
    if body is None:
        body = {}
    if not isinstance(body, dict):
        raise ApiError(400, "body must be a JSON object")
    return body


def check_name(name):
    if not isinstance(name, str) or len(name) > MAX_NAME_LENGTH or not NAME_PATTERN.fullmatch(name):
        raise ApiError(400, "invalid attachment name")
    return name


def parse_attachment(body):
    data = parse_object(body)
    if set(data) != {"name", "content"}:
        raise ApiError(400, "exactly name and content are required")
    name = check_name(data["name"])
    content = data["content"]
    if not isinstance(content, str) or not content:
        raise ApiError(400, "content must be a non-empty base64 string")
    too_large = ApiError(400, f"file must be at most {MAX_FILE_BYTES} bytes")
    if len(content) > (MAX_FILE_BYTES + 2) // 3 * 4:
        raise too_large
    try:
        decoded = base64.b64decode(content, validate=True)
    except ValueError:
        raise ApiError(400, "content must be a non-empty base64 string")
    if len(decoded) > MAX_FILE_BYTES:
        raise too_large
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
