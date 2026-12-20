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
| PUT | `/webhook` | `{"url": "..."}`; admin only; returns 200 and the URL |

Errors are `{"error": "message"}` with status 400 (validation), 401 (not authorized) or 404. Unknown fields are rejected. A failed update changes nothing.

## Webhook

When a task becomes `done` (by update, or created that way), it is POSTed as JSON to the webhook. There is one webhook for the board; it is kept in memory.

Setting it needs `Authorization: Bearer <token>`, where the token is the `TASKBOARD_ADMIN_TOKEN` environment variable. If that is unset, every call is rejected.

```sh
curl -X PUT http://127.0.0.1:8000/webhook \
  -H "Authorization: Bearer $TASKBOARD_ADMIN_TOKEN" \
  -d '{"url": "https://hooks.example.com/taskboard"}'
```

The URL must be http or https and resolve only to public addresses. Sending happens in the background with a 5 s timeout and no retry or redirects; failures are logged without the URL or task data. Proxy settings are ignored.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/webhook.py`: webhook URL checks and the default sender.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
