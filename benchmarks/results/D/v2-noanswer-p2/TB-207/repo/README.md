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
| POST | `/admin/reset` | deletes all tasks, returns 204; needs the admin token (see below) |

Errors are `{"error": "message"}` with status 400 (validation), 401, 404 or 429. Unknown fields are rejected. A failed update changes nothing.

## Resetting the board

`POST /admin/reset` is disabled (404) unless `TASKBOARD_ADMIN_TOKEN` is set to a non-empty value when the server starts. Use a long random ASCII token of at most 256 characters, for example from `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`.

```sh
curl -X POST -H "X-Admin-Token: $TASKBOARD_ADMIN_TOKEN" http://127.0.0.1:8000/admin/reset
```

A missing or wrong token gets 401. After 10 attempts in 60 seconds (successful or not, counted across all callers) further ones get 429. New task ids keep counting up after a reset.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
