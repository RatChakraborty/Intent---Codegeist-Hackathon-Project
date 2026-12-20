"""Serve the App over HTTP with the standard library."""

import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import App


def redact(text):
    """Hide share tokens, which appear in request paths."""
    return re.sub(r"""(shared(?:/|%2[fF])+)[^\s'"]+""", r"\1[redacted]", text)


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None
            response = app.request(
                self.command, self.path, body,
                headers=dict(self.headers.items()), client=self.client_address[0],
            )
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response.body)))
            self.end_headers()
            self.wfile.write(response.body)

        def log_message(self, format, *args):
            super().log_message("%s", redact(format % args))

        do_GET = do_POST = do_PATCH = do_DELETE = _serve

    return Handler


def main():
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(App()))
    print(f"Taskboard listening on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
