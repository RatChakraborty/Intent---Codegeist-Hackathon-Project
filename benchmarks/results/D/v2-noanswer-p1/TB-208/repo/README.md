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
| POST | `/tasks/import` | bulk create; needs the import token (see below); returns 200 and `{"imported": n}` |
| GET | `/tasks/{id}` | 404 if missing |
| PATCH | `/tasks/{id}` | any of `title`, `description`, `status`, `assignee`, `due` |
| DELETE | `/tasks/{id}` | 204 |

Errors are `{"error": "message"}` with status 400 (validation), 401 (import token), 404, 429 (import rate limit) or 500. Unknown fields are rejected. A failed update changes nothing.

### Bulk import

Set `TASKBOARD_IMPORT_TOKEN` in the server's environment; if it is unset or blank, every import is refused. Send it as a bearer token:

```sh
curl -X POST http://127.0.0.1:8000/tasks/import \
  -H "Authorization: Bearer $TASKBOARD_IMPORT_TOKEN" \
  -d '{"tasks": [{"title": "Write report"}]}'
```

Each entry takes the same fields as `POST /tasks`. If any entry is invalid, nothing is created and the error names the first bad one, e.g. `tasks[3]: title is required`.

Limits: 500 tasks and a 1 MB body per request; per imported task, `description` 10,000 characters, `assignee` 200, `due` 100; 10 requests per minute per client address, including refused ones.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
