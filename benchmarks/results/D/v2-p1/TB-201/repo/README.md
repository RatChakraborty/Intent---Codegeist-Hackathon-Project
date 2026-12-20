# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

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
| DELETE | `/tasks/{id}` | 204; also deletes the task's attachment files |
| POST | `/tasks/{id}/attachments` | `{"name", "content"}` (base64); returns 201 and `{"name", "size"}` |
| GET | `/tasks/{id}/attachments/{name}` | the file's bytes, as a download |

Errors are `{"error": "message"}` with status 400 (validation), 401, 404, 409, 429 or 500. Unknown fields are rejected. A failed update changes nothing.

## Attachments

Both attachment endpoints need `Authorization: Bearer <token>`, matching `TASKBOARD_ATTACHMENTS_TOKEN`. If that variable is not set, every attachment request is denied. The other endpoints need no token, so anyone who can reach the server can delete a task and its files.

```sh
TASKBOARD_ATTACHMENTS_TOKEN=... python3 -m taskboard
```

- Files are stored under `TASKBOARD_FILES_DIR` (default `./attachments`).
- Names are 1-100 ASCII letters, digits, spaces, `.`, `-` or `_`, starting with a letter or digit. Percent-encode spaces in the URL.
- Files are 1 byte to 5 MiB, at most 20 per task. An existing name is not overwritten (409).
- Each client address gets 60 attachment requests per minute.
- The server rejects any request body over 8 MiB.
- Tasks live in memory, so after a restart earlier files stay on disk but cannot be downloaded.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/attachments.py`: attachment files on disk.
- `taskboard/ratelimit.py`: per-client rate limit.
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
- `tests/test_attachments.py`: attachment tests.
