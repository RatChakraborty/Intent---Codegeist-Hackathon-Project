# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

To allow sharing, set `TASKBOARD_SHARE_API_KEY` to a long random secret. Without it every share request is denied.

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
| POST | `/tasks/{id}/share` | requires header `X-API-Key`; returns 201 and `{"token": "..."}` |
| GET | `/shared/{token}` | read-only `title`, `description`, `status`, `due` |

A share link lasts 7 days. Sharing the task again replaces it, and deleting the task ends it. Expired, replaced and unknown tokens return 404; malformed ones return 400. Both share endpoints allow 30 requests per minute per client address.

Errors are `{"error": "message"}` with status 400 (validation), 401 (share key), 404, 429 (rate limit) or 500. Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/ratelimit.py`: in-memory rate limiter.
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
