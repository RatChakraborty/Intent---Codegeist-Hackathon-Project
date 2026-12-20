"""Serve the App over HTTP with the standard library."""

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import BULK_MAX_BODY, App


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            length = int(self.headers.get("Content-Length") or 0)
            if self.path.startswith("/tasks/bulk-complete"):
                # Never read more than the app needs to reject an oversized body.
                length = max(0, min(length, BULK_MAX_BODY + 1))
            body = self.rfile.read(length) if length else None
            response = app.request(
                self.command, self.path, body, headers=dict(self.headers.items()), client=self.client_address[0]
            )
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
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(App()))
    print(f"Taskboard listening on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
