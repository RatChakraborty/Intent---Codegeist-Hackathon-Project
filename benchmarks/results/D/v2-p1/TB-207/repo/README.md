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
| DELETE | `/tasks/{id}` | 204 |
| POST | `/admin/reset` | admin only; body `{"token": "..."}`; deletes every task and returns 204 |

Errors are `{"error": "message"}` with status 400 (validation), 403, 404 or 429. Unknown fields are rejected. A failed update changes nothing.

### Resetting the board

Set `TASKBOARD_ADMIN_TOKEN` in the server's environment (use a long random value). `POST /admin/reset` returns 403 if the variable is unset or empty, or if the body's `token` does not match it (including a body that is not a JSON object). After 5 failed attempts within 60 seconds, every attempt returns 429 until the window passes. Task ids are not restarted by a reset.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
