# Taskboard

A tiny team task tracker served as a JSON API. Python 3.10+ standard library only, no dependencies.

## Run

```sh
python3 -m taskboard            # serves on http://127.0.0.1:8000 (set PORT to change)
```

Set `ADMIN_TOKEN` to a long random value to enable the admin endpoint, for example one from `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`.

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
| POST | `/admin/reset` | deletes all tasks, returns 204; ids are not reused; needs the admin token (below) |

`/admin/reset` requires `Authorization: Bearer <ADMIN_TOKEN>` and takes no body or query parameters. It returns 404 if `ADMIN_TOKEN` is unset or empty and 401 if the token is missing or wrong. After 5 failed attempts within 60 seconds it returns 429 to everyone, including holders of the right token, until the window passes.

```sh
curl -X POST -H "Authorization: Bearer $ADMIN_TOKEN" http://127.0.0.1:8000/admin/reset
```

Errors are `{"error": "message"}` with status 400 (validation) or 404 (plus 401 and 429 on the admin endpoint). Unknown fields are rejected. A failed update changes nothing.

## Layout

- `taskboard/app.py`: routing, handlers and validation. `App(clock=..., admin_token=...).request(method, path, body, headers)` returns a `Response`; tests call it directly without sockets.
- `taskboard/store.py`: in-memory storage (data is lost on restart).
- `taskboard/server.py`: `http.server` wrapper.
- `tests/test_baseline.py`: baseline tests.
