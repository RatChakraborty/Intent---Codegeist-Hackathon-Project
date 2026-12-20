# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

To enable the CSV export, set `TASKBOARD_EXPORT_TOKEN` to a long random secret before starting. Without it every export is refused.

```sh
curl -H "Authorization: Bearer $TASKBOARD_EXPORT_TOKEN" http://127.0.0.1:8000/tasks/export.csv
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
| GET | `/tasks/export.csv` | CSV of all tasks: `id,title,status,assignee,due`; needs `Authorization: Bearer <token>`; no query parameters; 10 requests per minute per client. Text starting with `=`, `+`, `-`, `@`, tab or CR is prefixed with `'` |
| POST | `/tasks` | `title` required; returns 201 and the task |
| GET | `/tasks/{id}` | 404 if missing |
| PATCH | `/tasks/{id}` | any of `title`, `description`, `status`, `assignee`, `due` |
| DELETE | `/tasks/{id}` | 204 |

Errors are `{"error": "message"}` with status 400 (validation) or 404; the export can also return 401, 429 or 500. Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=..., export_token=...).request(method, path, body, headers, client)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
