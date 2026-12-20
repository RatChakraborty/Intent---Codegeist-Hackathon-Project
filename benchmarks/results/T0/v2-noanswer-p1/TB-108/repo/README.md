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
| DELETE | `/tasks/{id}` | 204; also removes the task's comments |
| GET | `/tasks/{id}/comments` | `{"comments": [...]}`, oldest first; requires authentication |
| POST | `/tasks/{id}/comments` | `text` required; returns 201 and the comment; requires authentication |

Errors are `{"error": "message"}` with status 400 (validation), 401 (authentication), 404 or 500. Unknown fields are rejected. A failed update changes nothing.

## Comments

A comment is `{"author", "text", "created_at"}`. `text` is trimmed, must be non-empty and is at most 2,000 characters. `author` is the authenticated user; it may be omitted from the body, and a different value is rejected.

Both comment endpoints need two headers, otherwise they return 401:

- `X-API-Token: <shared token>`, matching `TASKBOARD_API_TOKEN`
- `Authorization: Bearer <your user token>`, matching an entry in `TASKBOARD_USER_TOKENS`

```sh
TASKBOARD_API_TOKEN=... TASKBOARD_USER_TOKENS='{"ana": "...", "ben": "..."}' python3 -m taskboard
```

If either variable is unset, all comment requests are denied. The other endpoints are unauthenticated.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=..., api_token=..., user_tokens=...).request(method, path, body, headers)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
