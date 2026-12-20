# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

Set `TASKBOARD_API_KEY` to a long random value to allow creating share links. While it is unset, sharing is refused.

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
| DELETE | `/tasks/{id}` | 204; its share link stops working |
| POST | `/tasks/{id}/share` | needs `Authorization: Bearer <TASKBOARD_API_KEY>`; returns 201 and `{"token"}`; replaces any earlier link |
| GET | `/shared/{token}` | public; `title`, `description`, `status`, `due`; 404 after 7 days, once replaced or once deleted |

Errors are `{"error": "message"}` with status 400 (validation), 401 (missing or wrong key), 404, 429 (rate limit: per client per minute, 10 share and 60 shared-link requests) or 500. Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body, headers, client)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/ratelimit.py`: in-memory rate limiter.
- `taskboard/server.py`: `http.server` wrapper; redacts share tokens from logs.
- `tests/test_baseline.py`: baseline tests.
