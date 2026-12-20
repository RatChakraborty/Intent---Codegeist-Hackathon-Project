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
| GET | `/settings/calendar` | admin only; `{"url", "api_key_last4"}`, both `null` until set |
| PUT | `/settings/calendar` | admin only; `url` and `api_key` both required; returns 200 and the same shape as GET |

Errors are `{"error": "message"}` with status 400 (validation), 401 (settings without a valid admin token), 404 or 500. Unknown fields are rejected. A failed update changes nothing.

## Calendar settings

Both endpoints require `Authorization: Bearer <admin token>`. Nothing is synced yet.

| Variable | Meaning |
| --- | --- |
| `TASKBOARD_ADMIN_TOKEN` | The admin token. If unset or empty, every settings request gets 401. |
| `TASKBOARD_CALENDAR_HOSTS` | Comma-separated hostnames a calendar `url` may use (exact match, no subdomains). If empty, every PUT is rejected. |

`url` must be https, at most 2048 characters, without embedded credentials. `api_key` is 8 to 512 printable ASCII characters without spaces; responses only ever show its last 4. The request body is limited to 8192 bytes. The server speaks plain HTTP on 127.0.0.1, so put TLS in front of it before exposing it.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
