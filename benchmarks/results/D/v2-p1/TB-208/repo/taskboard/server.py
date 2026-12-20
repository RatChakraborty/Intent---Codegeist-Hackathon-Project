"""Serve the App over HTTP with the standard library."""

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import MAX_IMPORT_BYTES, App


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            length = int(self.headers.get("Content-Length") or 0)
            # Keep at most one byte over the limit, enough for App to reject it.
            keep = max(0, min(length, MAX_IMPORT_BYTES + 1))
            body = self.rfile.read(keep) if keep else None
            left = length - keep
            while left > 0 and (chunk := self.rfile.read(min(left, 65536))):
                left -= len(chunk)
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
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(App()))
    print(f"Taskboard listening on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
