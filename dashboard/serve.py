#!/usr/bin/env python3
"""Intent build dashboard: a local, read-only view of one Jira issue's whole cycle.

    python3 dashboard/serve.py --repo . [--port 8765] [--no-open] [--issue KEY]

Binds to 127.0.0.1 only. Every API call needs the random token printed in the URL.
Standard library only (DISTILL_DASHBOARD_SPEC A.3).
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import mimetypes
import secrets
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import overview  # noqa: E402
import sources  # noqa: E402

STATIC = HERE / "static"
HOST = "127.0.0.1"
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'")
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
MAX_BODY = 64 * 1024
MAX_CONTEXT = 8000
RECHECK_BUDGET = 300


class Recheck:
    """Dashboard re-checks: run the installed checker on the working tree, keep results in memory.
    Writes nothing to the repository and uploads nothing (A.2.4)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.jobs: dict[str, dict] = {}
        self.running: str | None = None

    def start(self, root: Path) -> tuple[int, dict]:
        with self.lock:
            if self.running and self.jobs[self.running]["state"] == "running":
                return 409, {"error": "A re-check is already running.", "id": self.running}
            job_id = secrets.token_hex(8)
            self.jobs[job_id] = {"state": "running", "results": None, "seconds": None, "error": None,
                                 "startedAt": time.time(), "label": "Dashboard re-check (not sent to Jira)"}
            self.running = job_id
        threading.Thread(target=self._run, args=(root, job_id), daemon=True).start()
        return 200, {"id": job_id}

    def _run(self, root: Path, job_id: str) -> None:
        job = self.jobs[job_id]
        started = time.monotonic()
        try:
            mod, where = sources.load_checker(root)
            if mod is None:
                raise RuntimeError(where)
            spec = mod._load_spec(root / ".intent" / "spec.json")
            if spec is None:
                raise RuntimeError("No Intent spec in this repository.")
            cfg = mod._load_config(root)
            model, url, mode = cfg["model"], cfg["ollama"], cfg["mode"]
            cfg = None  # drop url and token at once
            status = sources.ollama_status(url)
            if not status["up"]:
                raise RuntimeError(f"Ollama is not running at {url}. Start it with: ollama serve")
            base = sources.read_text(root / ".intent" / "base") or None
            diff, incomplete = mod.collect_diff(root, base)
            if not diff.strip():
                raise RuntimeError("There are no code changes to check.")
            folder = Path(mod.__file__).resolve().parent
            prompt = mod.load_prompt("legacy" if mode == "legacy" else "line_reason" if mode == "line_reason"
                                     else "line", folder)
            reason_prompt = mod.load_prompt("line_reason", folder) if mode == "agree" else None
            results = mod.run_check(spec, diff, incomplete, prompt, model, url=url, mode=mode,
                                    reason_prompt=reason_prompt, budget_seconds=RECHECK_BUDGET)
            job.update({"state": "done", "results": results, "model": model, "mode": mode,
                        "specCreatedAt": spec.get("createdAt")})
        except Exception as e:
            job.update({"state": "failed", "error": str(e)[:300] or type(e).__name__})
        finally:
            job["seconds"] = round(time.monotonic() - started, 1)
            job["finishedAt"] = time.time()

    def get(self, job_id: str) -> dict | None:
        job = self.jobs.get(job_id)
        if not job:
            return None
        out = dict(job)
        if out["state"] == "running":
            out["elapsed"] = round(time.time() - out["startedAt"], 1)
        return out


class App:
    def __init__(self, root: Path, port: int, issue: str | None, token: str | None = None,
                 jira: sources.Jira | None = None):
        self.root = root.resolve()
        self.port = port
        self.issue_arg = issue
        self.token = token or secrets.token_urlsafe(24)
        self.jira = jira if jira is not None else sources.Jira()
        self.recheck = Recheck()
        self.allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        cfg = sources.public_config(self.root)
        sources.OUTBOUND.allow(cfg["ollama"])

    def issue(self, query: dict) -> str | None:
        q = (query.get("issue") or [None])[0]
        if q and not all(c.isalnum() or c in "-_" for c in q):
            q = None
        return overview.pick_issue(self.root, q or self.issue_arg)


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "IntentDashboard"
        sys_version = ""

        def log_message(self, fmt, *args):  # one short line per request; never the query string
            path = self.path.split("?", 1)[0]
            sys.stderr.write(f"{self.command} {path} {args[1] if len(args) > 1 else ''}\n")

        # -- helpers
        def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(status)
            for k, v in SECURITY_HEADERS.items():
                self.send_header(k, v)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, status: int, obj, extra: dict | None = None):
            self._send(status, json.dumps(obj).encode(), "application/json; charset=utf-8", extra)

        def _host_ok(self) -> bool:
            return (self.headers.get("Host") or "").lower() in app.allowed_hosts

        def _token_ok(self) -> bool:
            given = self.headers.get("X-Dashboard-Token") or ""
            return hmac.compare_digest(given.encode(), app.token.encode())

        def _guard(self, api: bool) -> bool:
            if not self._host_ok():
                self._json(403, {"error": "Forbidden host."})
                return False
            if api and not self._token_ok():
                self._json(403, {"error": "Missing or wrong dashboard token."})
                return False
            return True

        # -- static
        def _static(self, path: str):
            if path in ("", "/"):
                path = "/index.html"
            rel = urllib.parse.unquote(path.lstrip("/"))
            if rel.startswith("static/"):
                rel = rel[len("static/"):]
            try:
                target = (STATIC / rel).resolve()
            except (OSError, ValueError):
                return self._json(404, {"error": "Not found."})
            if not target.is_relative_to(STATIC.resolve()) or not target.is_file() or "\x00" in rel:
                return self._json(404, {"error": "Not found."})
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript",):
                ctype += "; charset=utf-8"
            self._send(200, target.read_bytes(), ctype)

        # -- routes
        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            parsed = urllib.parse.urlsplit(self.path)
            path, query = parsed.path, urllib.parse.parse_qs(parsed.query)
            api = path.startswith("/api/")
            if not self._guard(api):
                return
            if not api:
                return self._static(path)
            try:
                if path == "/api/overview":
                    data = overview.build(app.root, app.issue(query), app.jira)
                    body = json.dumps(data, sort_keys=True).encode()
                    etag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
                    if self.headers.get("If-None-Match") == etag:
                        self.send_response(304)
                        for k, v in SECURITY_HEADERS.items():
                            self.send_header(k, v)
                        self.send_header("ETag", etag)
                        self.end_headers()
                        return
                    return self._send(200, body, "application/json; charset=utf-8", {"ETag": etag})
                if path == "/api/diff":
                    return self._json(200, overview.diff_view(app.root, app.issue(query)))
                if path.startswith("/api/call/"):
                    try:
                        n = int(path.rsplit("/", 1)[1])
                    except ValueError:
                        return self._json(404, {"error": "Not found."})
                    row = overview.call_detail(app.root, n)
                    return self._json(200, row) if row else self._json(404, {"error": "Not found."})
                if path.startswith("/api/recheck/"):
                    job = app.recheck.get(path.rsplit("/", 1)[1])
                    return self._json(200, job) if job else self._json(404, {"error": "Not found."})
                if path == "/api/context/draft":
                    return self._json(200, {"text": draft_context(app.root)})
            except Exception as e:
                sys.stderr.write(f"error: {type(e).__name__}\n")
                return self._json(500, {"error": f"Server error ({type(e).__name__})."})
            return self._json(404, {"error": "Not found."})

        def do_POST(self):
            path = urllib.parse.urlsplit(self.path).path
            if not self._guard(True):
                return
            if path == "/api/recheck":
                status, body = app.recheck.start(app.root)
                return self._json(status, body)
            if path == "/api/context":
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    length = 0
                if length <= 0 or length > MAX_BODY:
                    return self._json(400, {"error": "Bad request."})
                try:
                    body = json.loads(self.rfile.read(length))
                except ValueError:
                    return self._json(400, {"error": "Bad request."})
                text = body.get("text") if isinstance(body, dict) else None
                if not isinstance(text, str) or len(text.strip()) > MAX_CONTEXT:
                    return self._json(400, {"error": f"Context must be text of at most {MAX_CONTEXT} characters."})
                issue = app.issue({})
                if not issue:
                    return self._json(400, {"error": "No issue selected."})
                result = sources.write_context(app.root, issue, text.strip())
                return self._json(200 if result["ok"] else 502, result)
            return self._json(404, {"error": "Not found."})

    return Handler


def draft_context(root: Path) -> str:
    """A starting project summary built locally from the repository (A.4.10). Never sent anywhere."""
    parts = []
    readme = next((p for p in (root / "README.md", root / "readme.md", root / "README") if p.is_file()), None)
    if readme:
        text = readme.read_text(encoding="utf-8", errors="replace")
        sections = text.split("\n## ")
        parts.append(sections[0].strip())
        for s in sections[1:]:
            title = s.split("\n", 1)[0].strip().lower()
            if any(w in title for w in ("api", "endpoint", "layout")):
                parts.append("## " + s.strip())
    folders = sorted(p.name for p in root.iterdir()
                     if p.is_dir() and not p.name.startswith(".") and p.name not in ("node_modules", "__pycache__"))
    if folders:
        parts.append("Top-level folders: " + ", ".join(folders[:30]))
    test = None
    pkg = sources.read_json(root / "package.json")
    if isinstance(pkg, dict) and isinstance(pkg.get("scripts"), dict) and pkg["scripts"].get("test"):
        test = "npm test"
    elif (root / "pytest.ini").exists() or (root / "pyproject.toml").exists() or (root / "tests").is_dir():
        test = "python3 -m pytest"
    elif (root / "go.mod").exists():
        test = "go test ./..."
    if test:
        parts.append(f"Tests: {test}")
    return "\n\n".join(parts)[:MAX_CONTEXT]


def serve(root: Path, port: int, issue: str | None, open_browser: bool) -> None:
    server = None
    for p in range(port, port + 11):
        try:
            server = ThreadingHTTPServer((HOST, p), None)
            port = p
            break
        except OSError:
            continue
    if server is None:
        sys.exit(f"No free port between {port} and {port + 10}.")
    app = App(root, port, issue)
    server.RequestHandlerClass = make_handler(app)
    server.daemon_threads = True
    url = f"http://127.0.0.1:{port}/?t={app.token}"
    print(f"Intent dashboard for {app.root}\n{url}", flush=True)
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Intent build dashboard")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--issue")
    a = ap.parse_args(argv)
    root = Path(a.repo).resolve()
    if not root.is_dir():
        sys.exit(f"Not a folder: {root}")
    serve(root, a.port, a.issue, not a.no_open)
    return 0


if __name__ == "__main__":
    sys.exit(main())
