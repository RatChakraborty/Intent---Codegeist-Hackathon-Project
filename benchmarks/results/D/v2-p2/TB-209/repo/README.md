# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

Set `TASKBOARD_ADMIN_TOKEN` to allow changing the reminder template. It is read at startup.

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
| DELETE | `/tasks/{id}` | 204 |
| PUT | `/reminder-template` | `{"template": "..."}`; needs `Authorization: Bearer <admin token>`; returns 200 |
| GET | `/tasks/{id}/reminder` | `{"text": "..."}`; 404 if the task is missing or no template is set |

Errors are `{"error": "message"}` with status 400 (validation), 401 (missing or wrong token), 403 (no admin token configured), 404 or 500. Unknown fields are rejected. A failed update changes nothing.

There is one reminder template for the whole app (at most 1000 characters). It may use any task field as a placeholder, such as `{title}`; all other braces, including format specifiers and `{{`, are rejected. A `null` value renders as empty text.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
