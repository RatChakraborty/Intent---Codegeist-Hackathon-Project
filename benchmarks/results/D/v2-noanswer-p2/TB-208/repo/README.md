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
| POST | `/tasks/import` | `{"tasks": [...]}`; needs a token; returns 200 and `{"imported": n}` |
| GET | `/tasks/{id}` | 404 if missing |
| PATCH | `/tasks/{id}` | any of `title`, `description`, `status`, `assignee`, `due` |
| DELETE | `/tasks/{id}` | 204 |

Errors are `{"error": "message"}` with status 400 (validation), 401 or 429 (import only), 404 or 500. Unknown fields are rejected. A failed update changes nothing.

### Bulk import

Set `TASKBOARD_IMPORT_TOKEN` before starting the server and send `Authorization: Bearer <token>`. All imports are denied if it is unset.

Each entry has the same fields as `POST /tasks`. If any entry is invalid, nothing is created and the error names the first one by its index, counting from 0 (`tasks[2]: title is required`).

Limits: 500 tasks and a 1,000,000 byte body per import; `description` 10,000, `assignee` 200 and `due` 40 characters; 10 import requests per client address per minute.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
