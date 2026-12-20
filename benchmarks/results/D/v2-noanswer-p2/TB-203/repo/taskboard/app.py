"""Request handling for the Taskboard API.

App.request(method, path, body=None, headers=None) returns a Response. The HTTP server in
server.py and the tests both go through it, so no sockets are needed in tests.
"""

import csv
import hmac
import io
import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .store import TaskStore

STATUSES = ("todo", "doing", "done")
EDITABLE = ("title", "description", "status", "assignee", "due")
MANAGER_TOKEN_HEADER = "X-Manager-Token"
# A cell starting with one of these may be run as a formula by Excel.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")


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


def csv_cell(text):
    return "'" + text if text.startswith(FORMULA_PREFIXES) else text


class App:
    def __init__(self, clock=utc_now, manager_token=None):
        self.clock = clock
        self.manager_token = manager_token
        self.store = TaskStore()
        self.routes = [
            ("GET", r"/health", self.health),
            ("GET", r"/reports/workload\.csv", self.workload_report),
            ("GET", r"/tasks", self.list_tasks),
            ("POST", r"/tasks", self.create_task),
            ("GET", r"/tasks/(\d+)", self.get_task),
            ("PATCH", r"/tasks/(\d+)", self.update_task),
            ("DELETE", r"/tasks/(\d+)", self.delete_task),
        ]

    # ---- dispatch -------------------------------------------------------

    def request(self, method, path, body=None, headers=None):
        headers = {k.lower(): v for k, v in (headers or {}).items()}
        parts = urlsplit(path)
        query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        for route_method, pattern, handler in self.routes:
            match = re.fullmatch(pattern, parts.path)
            if match and route_method == method:
                try:
                    return handler(*match.groups(), query=query, body=body, headers=headers)
                except ApiError as err:
                    return json_response(err.status, {"error": err.message})
                except Exception:
                    logging.exception("request failed")
                    return json_response(500, {"error": "internal error"})
        return json_response(404, {"error": "not found"})

    def now_iso(self):
        return self.clock().isoformat(timespec="seconds")

    def find(self, task_id):
        task = self.store.get(int(task_id))
        if task is None:
            raise ApiError(404, "task not found")
        return task

    def require_manager(self, headers):
        """Deny unless a manager token is configured and the caller sent it."""
        sent = headers.get(MANAGER_TOKEN_HEADER.lower(), "")
        if not self.manager_token or not hmac.compare_digest(
            sent.encode("utf-8", "surrogatepass"),
            self.manager_token.encode("utf-8", "surrogatepass"),
        ):
            raise ApiError(403, "forbidden")

    # ---- handlers -------------------------------------------------------

    def health(self, query, body, headers):
        return json_response(200, {"ok": True})

    def list_tasks(self, query, body, headers):
        tasks = self.store.all()
        if "status" in query:
            tasks = [t for t in tasks if t["status"] == query["status"]]
        if "assignee" in query:
            tasks = [t for t in tasks if t["assignee"] == query["assignee"]]
        return json_response(200, {"tasks": tasks})

    def create_task(self, query, body, headers):
        data = parse_object(body)
        if "title" not in data:
            raise ApiError(400, "title is required")
        task = {"title": "", "description": "", "status": "todo", "assignee": None, "due": None}
        apply_fields(task, data)
        task["created_at"] = task["updated_at"] = self.now_iso()
        return json_response(201, self.store.add(task))

    def get_task(self, task_id, query, body, headers):
        return json_response(200, self.find(task_id))

    def update_task(self, task_id, query, body, headers):
        task = self.find(task_id)
        data = parse_object(body)
        candidate = dict(task)
        apply_fields(candidate, data)
        candidate["updated_at"] = self.now_iso()
        task.update(candidate)
        return json_response(200, task)

    def delete_task(self, task_id, query, body, headers):
        self.find(task_id)
        self.store.delete(int(task_id))
        return Response(204)

    def workload_report(self, query, body, headers):
        self.require_manager(headers)
        counts = {}  # assignee -> [open, done]
        for task in self.store.all():
            row = counts.setdefault(task["assignee"], [0, 0])
            row[task["status"] == "done"] += 1

        out = io.StringIO()
        writer = csv.writer(out, quoting=csv.QUOTE_ALL)
        writer.writerow(["assignee", "open", "done"])
        # Unassigned (None) goes last, as an empty cell.
        for assignee in sorted(counts, key=lambda name: (name is None, name or "")):
            writer.writerow([csv_cell(assignee or ""), *counts[assignee]])

        # The byte order mark makes Excel read the file as UTF-8. "replace" covers
        # lone surrogates, which JSON input allows but UTF-8 cannot encode.
        data = out.getvalue().encode("utf-8-sig", "replace")
        res = Response(200, data, "text/csv; charset=utf-8")
        res.headers["Content-Disposition"] = 'attachment; filename="workload.csv"'
        res.headers["Cache-Control"] = "no-store"
        return res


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
