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
| DELETE | `/tasks/{id}` | 204; also deletes the task's attachments |
| POST | `/tasks/{id}/attachments` | `{"name", "content": "<base64>"}`; token required; returns 201 and `{"name", "size"}` |
| GET | `/tasks/{id}/attachments/{name}` | the file's bytes; token required; percent-encode the name |

Errors are `{"error": "message"}` with status 400 (validation), 401, 404, 409, 429 or 500. Unknown fields are rejected. A failed update changes nothing.

## Attachments

Set `TASKBOARD_TOKEN` and send it as `Authorization: Bearer <token>`. With no token configured, every attachment request is refused. Files are kept in `TASKBOARD_FILES_DIR` (default `attachments`).

- Names: up to 100 characters; letters, digits, spaces and `. _ - ( )`, starting with a letter or digit. A name can be used once per task (409).
- Limits: 5 MiB per file, 20 files per task, 60 attachment requests per minute per client address. The server rejects any request body over about 7 MiB.
- Tasks are in memory, so after a restart old files stay on disk but are no longer served.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=..., files_dir=..., token=...).request(method, path, body, headers=..., client=...)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/attachments.py`: attachment files on disk and the rate limiter.
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
- `tests/test_attachments.py`: attachment tests.
