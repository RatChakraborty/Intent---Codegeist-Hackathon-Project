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
| POST | `/tasks/import` | `{"tasks": [...]}`; needs a token (below); returns 200 and `{"imported": n}` |
| GET | `/tasks/{id}` | 404 if missing |
| PATCH | `/tasks/{id}` | any of `title`, `description`, `status`, `assignee`, `due` |
| DELETE | `/tasks/{id}` | 204 |

Errors are `{"error": "message"}` with status 400 (validation) or 404. Unknown fields are rejected. A failed update changes nothing.

### Bulk import

Set `TASKBOARD_IMPORT_TOKEN` before starting the server and send `Authorization: Bearer <token>`. If the variable is unset or blank, every import is refused with 401.

- Each entry takes the same fields as `POST /tasks`. Invalid entries are skipped and the valid ones are imported.
- More than 500 entries, or a body over 8 MiB, is rejected with 400 and creates nothing.
- Imported entries are limited to 10,000 characters for `description`, 200 for `assignee` and 100 for `due`; longer ones are skipped.
- Each client address gets 10 import attempts per minute, including failed ones; after that the response is 429.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
