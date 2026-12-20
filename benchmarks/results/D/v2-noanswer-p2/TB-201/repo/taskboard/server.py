"""Serve the App over HTTP with the standard library."""

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import App, json_response
from .attachments import MAX_FILE_BYTES

# A largest-size file as base64, plus room for the rest of the JSON.
MAX_BODY_BYTES = (MAX_FILE_BYTES + 2) // 3 * 4 + 64 * 1024


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY_BYTES:
                self.close_connection = True
                self._send(json_response(400, {"error": "invalid or too large request body"}))
                return
            body = self.rfile.read(length) if length else None
            self._send(app.request(
                self.command, self.path, body,
                headers=dict(self.headers), client=self.client_address[0],
            ))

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
        files_dir=os.environ.get("TASKBOARD_FILES_DIR") or "attachments",
        token=os.environ.get("TASKBOARD_TOKEN", "").strip() or None,
    )
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    print(f"Taskboard listening on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
