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
| PUT | `/webhook` | `{"url": "..."}`; needs the `X-Admin-Token` header; returns 200 and the URL |

Errors are `{"error": "message"}` with status 400 (validation), 401 (webhook token), 404 or 500. Unknown fields are rejected. A failed update changes nothing.

## Webhook

When a task becomes `done` (by update, or created as `done`), it is sent as a JSON POST to the board's one webhook. Sending happens in the background: one attempt, 5 second timeout, no redirects. A failure is logged and does not affect the task. The webhook is kept in memory and is lost on restart.

Both settings are required; without them `PUT /webhook` rejects every request.

| Variable | Meaning |
| --- | --- |
| `TASKBOARD_ADMIN_TOKEN` | value the `X-Admin-Token` header must match |
| `TASKBOARD_WEBHOOK_HOSTS` | comma-separated host names a webhook may use (exact match, no wildcards) |

The URL must be `http` or `https`, without credentials, and its host must resolve only to public addresses. This is checked when it is set and again on each send. For a private certificate authority, set `SSL_CERT_FILE` to its CA file.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/webhook.py`: webhook URL checks and delivery. `App(send=...)` replaces the sender, called as `send(url, task)`.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
