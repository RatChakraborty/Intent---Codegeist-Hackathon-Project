# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

Calendar settings are configured with environment variables:

- `TASKBOARD_ADMIN_TOKEN`: token required by `/settings/calendar`. If unset, every request to it gets 401.
- `TASKBOARD_CALENDAR_HOSTS`: comma-separated hostnames allowed in the calendar `url`. If empty, every `url` is rejected.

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
| GET | `/settings/calendar` | admin only; `{"url", "api_key_set"}`, `url` is `null` until set |
| PUT | `/settings/calendar` | admin only; `url` and `api_key` both required; returns the same shape as GET |

Admin only means an `Authorization: Bearer <token>` header. The calendar `url` must be https, on an allowed host, without credentials and at most 2048 characters. `api_key` is 1 to 512 printable ASCII characters without spaces and is never returned. Request bodies over 1 MiB are rejected (8 KiB for calendar settings).

Errors are `{"error": "message"}` with status 400 (validation), 401 (not authorized), 404 or 500 (unexpected). Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
