"""Serve the App over HTTP with the standard library."""

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .app import IMPORT_MAX_BYTES, App


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            length = int(self.headers.get("Content-Length") or 0)
            if urlsplit(self.path).path == "/tasks/import":
                body = self._read_bounded(length, IMPORT_MAX_BYTES)
            else:
                body = self.rfile.read(length) if length else None
            response = app.request(
                self.command, self.path, body, headers=self.headers, client=self.client_address[0]
            )
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response.body)))
            self.end_headers()
            self.wfile.write(response.body)

        def _read_bounded(self, length, limit):
            """Keep at most limit + 1 bytes, enough for the app to reject an oversized body."""
            length = max(length, 0)
            body = self.rfile.read(min(length, limit + 1))
            # Discard a moderate excess so the client can still read the 400.
            excess = min(length - len(body), limit)
            while excess > 0:
                chunk = self.rfile.read(min(excess, 65536))
                if not chunk:
                    break
                excess -= len(chunk)
            return body or None

        do_GET = do_POST = do_PATCH = do_DELETE = _serve

    return Handler


def main():
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(App()))
    print(f"Taskboard listening on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
