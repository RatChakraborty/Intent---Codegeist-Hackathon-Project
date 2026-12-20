"""Serve the App over HTTP with the standard library."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import App, json_response

# Room for a 2,000-character comment even when every character is \u-escaped.
MAX_COMMENT_BODY = 64 * 1024


def load_user_tokens(raw):
    """Parse TASKBOARD_USER_TOKENS, a JSON object of user name to token."""
    if not raw:
        return {}
    try:
        tokens = json.loads(raw)
    except ValueError:
        tokens = None
    if (
        not isinstance(tokens, dict)
        or not all(name and isinstance(t, str) and t for name, t in tokens.items())
        or len(set(tokens.values())) != len(tokens)
    ):
        # Deliberately omits the value, which holds secrets.
        raise SystemExit("TASKBOARD_USER_TOKENS must be a JSON object of user name to unique, non-empty token")
    return tokens


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            is_comment = self.path.split("?")[0].endswith("/comments")
            if length < 0 or (is_comment and length > MAX_COMMENT_BODY):
                response = json_response(400, {"error": "invalid or too large request body"})
            else:
                body = self.rfile.read(length) if length else None
                response = app.request(self.command, self.path, body, dict(self.headers))
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response.body)))
            self.end_headers()
            self.wfile.write(response.body)

        do_GET = do_POST = do_PATCH = do_DELETE = _serve

    return Handler


def main():
    port = int(os.environ.get("PORT", "8000"))
    app = App(
        api_token=os.environ.get("TASKBOARD_API_TOKEN"),
        user_tokens=load_user_tokens(os.environ.get("TASKBOARD_USER_TOKENS")),
    )
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    print(f"Taskboard listening on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
