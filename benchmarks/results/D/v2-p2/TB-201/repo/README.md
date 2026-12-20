# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

| Variable | Notes |
| --- | --- |
| `TASKBOARD_TOKEN` | bearer token for attachments, read at startup; if unset or empty, every attachment request is denied |
| `TASKBOARD_FILES_DIR` | where attachments are kept; defaults to `files` |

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
| POST | `/tasks/{id}/attachments` | `{"name", "content"}` (base64); returns 201 and `{"name", "size"}` |
| GET | `/tasks/{id}/attachments/{name}` | the file's bytes; percent-encode `name` |

Both attachment endpoints need `Authorization: Bearer <TASKBOARD_TOKEN>` and share a limit of 30 requests per client per minute. A file is 1 byte to 5 MiB, with at most 20 per task. Names are at most 100 characters, cannot start with `.`, and cannot contain slashes or control characters. An existing name is not overwritten. The server rejects request bodies over 8 MiB.

Tasks are kept in memory, so after a restart earlier attachments stay on disk but are no longer reachable.

Errors are `{"error": "message"}` with status 400 (validation), 401, 404, 409 (name taken), 429 or 500. Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=..., files_dir=...).request(method, path, body, headers, client)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/ratelimit.py`: in-memory rate limiter.
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
