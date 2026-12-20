# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

The comment endpoints need per-user tokens in `TASKBOARD_API_TOKENS`, as comma-separated `user:token` pairs (for example `ana:<token>,ben:<token>`). Use long random tokens without commas. If it is unset, all comment requests are denied.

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
| DELETE | `/tasks/{id}` | 204; also deletes its comments |
| GET | `/tasks/{id}/comments` | token required; `{"comments": [...]}`, oldest first |
| POST | `/tasks/{id}/comments` | token required; `author` (must be the token's user, up to 100 characters) and `text` (up to 2,000); returns 201 and the comment |

A comment is `{"author", "text", "created_at"}`. Send the token as `Authorization: Bearer <token>`.

Errors are `{"error": "message"}` with status 400 (validation), 401 (missing or wrong token), 403 (`author` is not the caller), 404 or 500. Request bodies over 1 MiB get 400. Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=..., tokens=...).request(method, path, body, headers)` returns a `Response`; tests call it directly without sockets.
- `taskboard/auth.py`: per-user token parsing and checking.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
