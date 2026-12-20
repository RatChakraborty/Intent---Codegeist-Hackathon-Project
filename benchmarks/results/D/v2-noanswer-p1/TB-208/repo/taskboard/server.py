"""Serve the App over HTTP with the standard library."""

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .app import IMPORT_MAX_BYTES, App, json_response


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length < 0:
                self._send(json_response(400, {"error": "invalid Content-Length"}))
                return
            body = self._read_body(length) if length else None
            response = app.request(
                self.command, self.path, body, headers=self.headers, client=self.client_address[0]
            )
            self._send(response)

        def _read_body(self, length):
            if urlsplit(self.path).path != "/tasks/import":
                return self.rfile.read(length)
            # Keep just enough for the app to see the body is too large, and
            # discard the rest so the client can still read the response.
            body = self.rfile.read(min(length, IMPORT_MAX_BYTES + 1))
            remaining = length - len(body)
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 65536))
                if not chunk:
                    break
                remaining -= len(chunk)
            return body

        def _send(self, response):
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
