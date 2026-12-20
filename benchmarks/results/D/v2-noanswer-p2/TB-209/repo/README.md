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
| PUT | `/reminder-template` | `{"template": "..."}`; needs a token; returns 200 and the template |
| GET | `/tasks/{id}/reminder` | `{"text": "..."}`; 404 if the task is missing or no template is set |

### Reminder text

There is one template for the whole app instance. Setting it requires `Authorization: Bearer <token>`, where the token is the value of the `TASKBOARD_API_TOKEN` environment variable. If the variable is unset, every PUT is rejected. Reading a reminder needs no token.

A template is at most 1000 characters. Placeholders are exact task field names, such as `{title}` or `{due}`; write `{{` and `}}` for literal braces. Any other brace syntax is rejected. A `null` value renders as empty text.

Errors are `{"error": "message"}` with status 400 (validation), 401 (missing or wrong token) or 404. Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=...).request(method, path, body)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
