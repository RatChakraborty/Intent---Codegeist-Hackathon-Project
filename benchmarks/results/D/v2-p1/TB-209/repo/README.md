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
| GET | `/tasks/{id}/reminder` | `{"text": "..."}`; 404 if missing |
| PUT | `/reminder-template` | `{"template": "..."}`; admin token required; returns 200 and the template |

Errors are `{"error": "message"}` with status 400 (validation), 401 (admin token), 404 or 500 (unexpected error). Unknown fields are rejected. A failed update changes nothing.

## Reminders

There is one template for the whole instance, at most 500 characters. The default is `Reminder: {title} is due {due}`. Placeholders are the task fields, for example `Hi {assignee}, {title} is due {due}`. A `null` field renders as empty text. Unknown placeholders and unmatched braces are rejected, and there is no way to write a literal brace. The template is kept in memory and lost on restart.

To change it, start the server with `TASKBOARD_ADMIN_TOKEN` set (ASCII) and send `Authorization: Bearer <token>`. Without a configured token, every PUT is rejected.

```sh
curl -X PUT http://127.0.0.1:8000/reminder-template \
  -H "Authorization: Bearer $TASKBOARD_ADMIN_TOKEN" \
  -d '{"template": "Hi {assignee}, {title} is due {due}"}'
```

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
