# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

Deleting, restoring and listing deleted tasks require a token. Set `TASKBOARD_TOKEN` before starting the server and send it as `Authorization: Bearer <token>`. If it is unset or blank, those requests are always denied.

```sh
TASKBOARD_TOKEN=your-secret python3 -m taskboard
curl -X DELETE -H "Authorization: Bearer your-secret" http://127.0.0.1:8000/tasks/1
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
| GET | `/tasks` | `{"tasks": [...]}` in id order; optional `status` and `assignee` filters; `deleted=true` lists only deleted tasks, each with `deleted_at` (token required); `deleted` must be `true` or `false` |
| POST | `/tasks` | `title` required; returns 201 and the task |
| GET | `/tasks/{id}` | 404 if missing |
| PATCH | `/tasks/{id}` | any of `title`, `description`, `status`, `assignee`, `due` |
| DELETE | `/tasks/{id}` | 204; token required. The task can be restored until the server restarts |
| POST | `/tasks/{id}/restore` | token required; returns 200 and the task, 404 if it is not deleted |

Errors are `{"error": "message"}` with status 400 (validation), 403 (missing or wrong token), 404 or 500 (unexpected error). Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
