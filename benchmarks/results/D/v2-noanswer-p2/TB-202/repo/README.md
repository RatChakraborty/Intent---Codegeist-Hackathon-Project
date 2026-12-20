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
| PUT | `/webhook` | `{"url": "..."}`; needs `Authorization: Bearer <token>`; returns 200 and the URL |

Errors are `{"error": "message"}` with status 400 (validation), 401 (`PUT /webhook` without a valid token) or 404. Unknown fields are rejected. A failed update changes nothing.

## Webhook

The board has one webhook, kept in memory. When a task becomes `done` (by update, or created as `done`), it is sent to the URL as a JSON `POST`. Delivery runs in the background with a 5 s network timeout, no retries and no redirects; failures are logged without the URL or task contents.

| Variable | Meaning |
| --- | --- |
| `WEBHOOK_TOKEN` | Token required by `PUT /webhook`. Unset: every call is rejected. |
| `WEBHOOK_ALLOWED_HOSTS` | Comma-separated host names the URL may use (HTTPS only). Unset: every URL is rejected. |

For a receiver with a private certificate, set `SSL_CERT_FILE` to the CA file.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/webhook.py`: webhook URL validation and delivery.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
- `tests/test_webhook.py`: webhook tests.
