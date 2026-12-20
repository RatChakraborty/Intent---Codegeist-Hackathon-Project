# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

Set `TASKBOARD_SHARE_SECRET` to a long random value to enable sharing. While it is unset, all share and revoke requests are rejected.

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
| DELETE | `/tasks/{id}` | 204; also revokes its share links |
| POST | `/tasks/{id}/share` | needs `Authorization: Bearer <secret>`; returns 201 and `{"token": "..."}` |
| DELETE | `/tasks/{id}/share` | same authorization; revokes all of the task's links; 204 |
| GET | `/shared/{token}` | the task, read-only; 404 if unknown, revoked or expired (7 days) |

Errors are `{"error": "message"}` with status 400 (validation), 401 (share authorization), 404, 429 (share rate limit: 30 share/revoke and 60 views per client per minute) or 500. Unknown fields are rejected. A failed update changes nothing.

Only share and revoke require the secret; the other `/tasks` endpoints have no authentication. To give someone outside the team access, expose only `/shared/` to them (for example through a reverse proxy).

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data and share links are lost on restart).
- `taskboard/ratelimit.py`: rate limiter for the share endpoints.
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
