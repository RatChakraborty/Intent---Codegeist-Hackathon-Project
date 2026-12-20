"""Serve the App over HTTP with the standard library."""

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import App, json_response
from .attachments import MAX_CONTENT_CHARS

# Room for a full-size attachment plus its JSON wrapping.
MAX_BODY_BYTES = MAX_CONTENT_CHARS + 256 * 1024


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            declared = (self.headers.get("Content-Length") or "0").strip()
            if not (declared.isascii() and declared.isdigit()):
                return self._send(json_response(400, {"error": "invalid Content-Length"}))
            # Compare digit counts first so a huge header is never converted.
            digits = declared.lstrip("0")
            if len(digits) > len(str(MAX_BODY_BYTES)) or int(digits or 0) > MAX_BODY_BYTES:
                return self._send(json_response(413, {"error": "request body too large"}))
            length = int(digits or 0)
            body = self.rfile.read(length) if length else None
            self._send(
                app.request(
                    self.command,
                    self.path,
                    body,
                    headers=dict(self.headers),
                    client=self.client_address[0],
                )
            )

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
    app = App(
        files_dir=os.environ.get("TASKBOARD_FILES_DIR") or ".taskboard-files",
        token=os.environ.get("TASKBOARD_TOKEN"),
    )
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    print(f"Taskboard listening on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
