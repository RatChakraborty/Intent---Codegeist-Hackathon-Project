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
| GET | `/reports/workload.csv` | manager token required; CSV for Excel, see below |

Errors are `{"error": "message"}` with status 400 (validation), 403 (report access), 404 or 500. Unknown fields are rejected. A failed update changes nothing.

## Workload report

`GET /reports/workload.csv` returns `assignee,open,done`, one row per assignee. `open` is every task that is not done. Assignees are grouped by the exact stored string; tasks without one are counted in a final `(unassigned)` row. Names that a spreadsheet would run as a formula are prefixed with `'`. It takes no query parameters.

Set `TASKBOARD_MANAGER_TOKEN` when starting the server and send the same value in the `X-Manager-Token` header. If the variable is unset or the token is wrong, the response is 403. A browser or Excel's File > Open cannot send the header, so download the file first:

```sh
curl -f -H "X-Manager-Token: $TASKBOARD_MANAGER_TOKEN" -o workload.csv http://127.0.0.1:8000/reports/workload.csv
```

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body, headers)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
