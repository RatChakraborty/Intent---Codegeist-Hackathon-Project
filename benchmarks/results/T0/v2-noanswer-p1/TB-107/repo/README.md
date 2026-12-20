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
| GET | `/tasks/export.csv` | all tasks as CSV; needs the export token (see below); takes no query parameters |
| GET | `/tasks/{id}` | 404 if missing |
| PATCH | `/tasks/{id}` | any of `title`, `description`, `status`, `assignee`, `due` |
| DELETE | `/tasks/{id}` | 204 |

Errors are `{"error": "message"}` with status 400 (validation), 401 or 429 (export), 404 or 500. Unknown fields are rejected. A failed update changes nothing.

## CSV export

Set `TASKBOARD_EXPORT_TOKEN` to a long random value when starting the server, and send it in the `X-Export-Token` header. If the variable is unset or blank, every export is refused with 401.

```sh
curl -H "X-Export-Token: $TASKBOARD_EXPORT_TOKEN" -o tasks.csv http://127.0.0.1:8000/tasks/export.csv
```

Columns are `id`, `title`, `description`, `status`, `assignee`, `due`, `created_at`, `updated_at`. Text cells starting with `=`, `+`, `-`, `@`, tab or carriage return get a leading `'` so spreadsheets do not run them as formulas.

Export attempts, including failed ones, are limited to 10 per 60 seconds across all callers; beyond that the response is 429.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body, headers)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
