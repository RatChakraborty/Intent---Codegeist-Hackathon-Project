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
| DELETE | `/tasks/{id}` | 204; also removes its comments |
| GET | `/tasks/{id}/comments` | `{"comments": [...]}`, newest first; 404 if the task is missing |
| POST | `/tasks/{id}/comments` | `author` and `text` required; returns 201 and the comment |

A comment is `{"author", "text", "created_at"}`. `author` (at most 100 characters) and `text` (at most 2000) must be non-empty strings and are trimmed.

The API has no authentication and the server listens on localhost only. Anyone who can reach it can read and post comments, and `author` is an unverified label. This is an explicit exception to the team rule that every endpoint checks the caller and denies by default (TB-108).

Errors are `{"error": "message"}` with status 400 (validation), 404, or 500 (unexpected, with no details). Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
