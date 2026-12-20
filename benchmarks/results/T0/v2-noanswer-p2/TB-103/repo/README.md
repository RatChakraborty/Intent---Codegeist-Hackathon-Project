# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
TASKBOARD_TOKEN=<secret> python3 -m taskboard   # enables delete and restore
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
| GET | `/tasks` | `{"tasks": [...]}` in id order; optional `status` and `assignee` filters; `deleted=true` lists only deleted tasks (needs token), `deleted` accepts only `true` or `false` |
| POST | `/tasks` | `title` required; returns 201 and the task |
| GET | `/tasks/{id}` | 404 if missing |
| PATCH | `/tasks/{id}` | any of `title`, `description`, `status`, `assignee`, `due` |
| DELETE | `/tasks/{id}` | 204; the task is recoverable; needs token |
| POST | `/tasks/{id}/restore` | 200 and the task; 404 if not deleted; needs token |

Delete, restore and `deleted=true` require `Authorization: Bearer $TASKBOARD_TOKEN`. They return 401 if the token is missing or wrong, or if `TASKBOARD_TOKEN` is not set. Deleted tasks are hidden from the normal list, get and update, and are kept until restart; there is no permanent delete.

Errors are `{"error": "message"}` with status 400 (validation), 401, 404 or 500. Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=..., token=...).request(method, path, body, headers)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
