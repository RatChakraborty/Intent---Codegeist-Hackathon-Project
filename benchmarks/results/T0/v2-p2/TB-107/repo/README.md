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
| GET | `/tasks/export.csv` | all tasks as CSV; needs the export token (see below) |
| GET | `/tasks/{id}` | 404 if missing |
| PATCH | `/tasks/{id}` | any of `title`, `description`, `status`, `assignee`, `due` |
| DELETE | `/tasks/{id}` | 204 |

Errors are `{"error": "message"}` with status 400 (validation) or 404. Unknown fields are rejected. A failed update changes nothing.

## CSV export

Set `TASKBOARD_EXPORT_TOKEN` to a long random secret before starting the server. If it is unset, every export is refused.

```sh
curl -H "Authorization: Bearer $TASKBOARD_EXPORT_TOKEN" http://127.0.0.1:8000/tasks/export.csv
```

The columns are `id,title,status,assignee,due`. Text cells starting with `=`, `+`, `-`, `@`, tab or carriage return get a leading `'` so spreadsheets do not run them as formulas.

A missing or wrong token gets 401 and query parameters get 400. The endpoint allows 10 requests per 60 seconds across all callers, failed ones included, then returns 429. An unexpected error returns 500 with a generic message.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body, headers)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
