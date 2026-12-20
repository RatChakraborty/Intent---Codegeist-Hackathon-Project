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
| POST | `/tasks/import` | `{"tasks": [...]}`; returns `{"imported": n}`; see below |
| GET | `/tasks/{id}` | 404 if missing |
| PATCH | `/tasks/{id}` | any of `title`, `description`, `status`, `assignee`, `due` |
| DELETE | `/tasks/{id}` | 204 |

Errors are `{"error": "message"}` with status 400 (validation), 403 (import token), 404, 429 (rate limit) or 500. Unknown fields are rejected. A failed update changes nothing.

### Import

Set `TASKBOARD_IMPORT_TOKEN` on the server and send the same value in the `X-Import-Token` header. If the variable is unset or empty, every import is refused with 403.

Each entry takes the same fields as `POST /tasks`. Invalid entries are skipped and the valid ones are imported. More than 500 entries, or a body over 2,000,000 bytes, is rejected with 400 and creates nothing. At most 10 import attempts per minute are accepted, counted across all callers, including refused ones.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body, headers)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
