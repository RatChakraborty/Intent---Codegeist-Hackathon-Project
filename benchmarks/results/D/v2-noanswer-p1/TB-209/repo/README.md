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
| PUT | `/reminder-template` | admin only; `{"template": "..."}`; returns 200 and the saved template |
| GET | `/tasks/{id}/reminder` | `{"text": "..."}`; 404 if the task is missing or no template is set |

Errors are `{"error": "message"}` with status 400 (validation), 403 (not allowed), 404 or 500 (generic). Unknown fields are rejected. A failed update changes nothing.

## Reminder template

There is one template for the whole instance. Placeholders are task field names, such as `{title}` or `{due}`; write `{{` and `}}` for literal braces. A `null` value renders as empty text. A template is limited to 1000 characters and 20 placeholders.

Changing it needs `Authorization: Bearer <token>`, where the token matches the `TASKBOARD_ADMIN_TOKEN` environment variable. If the variable is not set, every change is rejected.

```sh
TASKBOARD_ADMIN_TOKEN=choose-a-secret python3 -m taskboard
curl -X PUT http://127.0.0.1:8000/reminder-template \
  -H 'Authorization: Bearer choose-a-secret' \
  -d '{"template": "Hi {assignee}, {title} is due {due}"}'
```

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
