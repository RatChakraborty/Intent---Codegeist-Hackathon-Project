"""Serve the App over HTTP with the standard library."""

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .app import IMPORT_PATH, MAX_IMPORT_BYTES, App, json_response


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            if self.command == "POST" and urlsplit(self.path).path == IMPORT_PATH:
                # Check the declared size before reading. A negative length
                # would read until EOF, so only plain digits are accepted.
                declared = self.headers.get("Content-Length", "0").strip()
                if not (declared.isascii() and declared.isdigit()):
                    self._send(json_response(400, {"error": "invalid Content-Length"}))
                    return
                if int(declared) > MAX_IMPORT_BYTES:
                    self._send(json_response(400, {"error": f"body must be at most {MAX_IMPORT_BYTES} bytes"}))
                    return
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None
            response = app.request(
                self.command, self.path, body, headers=self.headers, client=self.client_address[0]
            )
            self._send(response)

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
