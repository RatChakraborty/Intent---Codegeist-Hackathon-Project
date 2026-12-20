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
| GET | `/reports/workload.csv` | managers only; see below |
| GET | `/tasks` | `{"tasks": [...]}` in id order; optional `status` and `assignee` filters |
| POST | `/tasks` | `title` required; returns 201 and the task |
| GET | `/tasks/{id}` | 404 if missing |
| PATCH | `/tasks/{id}` | any of `title`, `description`, `status`, `assignee`, `due` |
| DELETE | `/tasks/{id}` | 204 |

Errors are `{"error": "message"}` with status 400 (validation), 403 (not allowed), 404 or 500 (unexpected, no details). Unknown fields are rejected. A failed update changes nothing.

### Workload report

A CSV for Excel with the columns `assignee,open,done`, where `open` is every task that is not `done`. Assignees are matched exactly (`Ana` and `ana ` get separate rows). Unassigned tasks are in a final row with an empty assignee. Names that Excel could run as a formula are prefixed with `'`.

It requires the manager token in the `X-Manager-Token` header. Set the token with the `TASKBOARD_MANAGER_TOKEN` environment variable; if it is unset or empty, every request is denied.

```sh
TASKBOARD_MANAGER_TOKEN=... python3 -m taskboard
curl -H "X-Manager-Token: ..." -o workload.csv http://127.0.0.1:8000/reports/workload.csv
```

The other endpoints have no authentication.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=..., manager_token=...).request(method, path, body, headers)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
