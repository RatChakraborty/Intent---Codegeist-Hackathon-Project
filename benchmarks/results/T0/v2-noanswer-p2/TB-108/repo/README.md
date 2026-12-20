# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

Set `TASKBOARD_COMMENT_TOKEN` to enable comments. Without it, both comment endpoints return 401.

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
| DELETE | `/tasks/{id}` | 204; also removes its comments |
| GET | `/tasks/{id}/comments` | token required; `{"comments": [...]}`, oldest first |
| POST | `/tasks/{id}/comments` | token required; `author` and `text`; returns 201 and the comment |

A comment is `{"author", "text", "created_at"}`. `author` (up to 100 characters) and `text` (up to 2000) are required strings, trimmed and non-empty. A task holds at most 500 comments; further posts return 409. Comment requests send `Authorization: Bearer <token>`. `author` is a self-declared label and is not verified. Text is returned as written, so clients must escape it before rendering it as HTML.

Errors are `{"error": "message"}` with status 400 (validation), 401 (comment token), 404, 409 (comment limit) or 500 (unexpected failure). Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=..., comment_token=...).request(method, path, body, headers)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
