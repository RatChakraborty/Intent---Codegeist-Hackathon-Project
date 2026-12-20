"""Serve the App over HTTP with the standard library."""

import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import App


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None
            response = app.request(
                self.command,
                self.path,
                body,
                headers=self.headers,
                client=self.client_address[0],
            )
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response.body)))
            self.end_headers()
            self.wfile.write(response.body)

        def log_message(self, format, *args):
            # Share tokens are part of the URL and must not reach the log.
            message = re.sub(r"(shared(?:/|%2[Ff]))[^\s'\"]+", r"\1[redacted]", format % args)
            super().log_message("%s", message)

        do_GET = do_POST = do_PATCH = do_DELETE = _serve

    return Handler


def main():
    port = int(os.environ.get("PORT", "8000"))
    app = App(share_api_key=os.environ.get("TASKBOARD_SHARE_API_KEY"))
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    print(f"Taskboard listening on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
