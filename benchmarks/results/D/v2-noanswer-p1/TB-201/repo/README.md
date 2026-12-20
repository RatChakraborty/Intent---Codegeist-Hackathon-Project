# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

Attachments need `TASKBOARD_TOKEN` set to a long random secret; without it both attachment endpoints deny every request. Files go in `TASKBOARD_FILES_DIR` (default `.taskboard-files`). Use a folder only Taskboard writes to: it deletes the numbered subfolders as tasks are created and deleted.

## Test

```sh
python3 -m unittest discover -s tests -t .
```

## API

A task is `{"id", "title", "description", "status", "assignee", "due", "created_at", "updated_at"}`. `status` is `todo`, `doing` or `done`. `assignee` and `due` are strings or `null`. Timestamps are UTC ISO 8601.

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/health` | `{"ok": true}` |
| GET | `/tasks` | `{"tasks": [...]}` in id order; optional `status` and `assignee` filters |
| POST | `/tasks` | `title` required; returns 201 and the task |
| GET | `/tasks/{id}` | 404 if missing |
| PATCH | `/tasks/{id}` | any of `title`, `description`, `status`, `assignee`, `due` |
| DELETE | `/tasks/{id}` | 204; also deletes the task's attachments |
| POST | `/tasks/{id}/attachments` | token; `{"name", "content": "<base64>"}`; returns 201 and `{"name", "size"}` |
| GET | `/tasks/{id}/attachments/{name}` | token; the file's bytes as a download; percent-encode `name` |

Errors are `{"error": "message"}` with status 400 (validation), 401 (token), 404, 409 (attachment name taken), 413 (request body too large), 429 (rate limit) or 500. Unknown fields are rejected. A failed update changes nothing.

Attachment requests send `Authorization: Bearer <token>`. A file is at most 5 MB (5,242,880 bytes) and a task holds at most 10. Names are up to 100 characters, with no slashes, control characters or leading dot. Each client address gets 60 attachment requests and 10 failed tokens per minute.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/attachments.py`: attachment files and their limits.
- `taskboard/ratelimit.py`: sliding window rate limiter.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
