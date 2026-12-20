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
| PUT | `/webhook` | `{"url": "..."}`; admin only; sets the board's one webhook |

Errors are `{"error": "message"}` with status 400 (validation), 401 (webhook auth) or 404. Unknown fields are rejected. A failed update changes nothing.

## Webhook

When a task becomes `done` (by update, or created as `done`), it is POSTed as JSON to the webhook URL.

| Variable | Meaning |
| --- | --- |
| `WEBHOOK_ADMIN_TOKEN` | required for `PUT /webhook`, sent as `Authorization: Bearer <token>`; unset refuses everyone |
| `WEBHOOK_ALLOWED_HOSTS` | comma-separated exact host names; unset or empty rejects every URL |

The URL must be HTTPS. Sending happens in the background with a 5 s timeout, no retries and no redirects; failures are logged and do not affect the task update. The webhook is kept in memory and is lost on restart. For a private CA, set `SSL_CERT_FILE`.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=..., send=...).request(method, path, body, headers)` returns a `Response`; tests call it directly without sockets.
- `taskboard/webhook.py`: webhook URL checks and the default sender.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
