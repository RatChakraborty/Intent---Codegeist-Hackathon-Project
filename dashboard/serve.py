#!/usr/bin/env python3
"""Intent build dashboard: a local, read-only web page for one Jira issue's whole cycle.

    python3 path/to/dashboard/serve.py --repo .

Standard library only. Binds to 127.0.0.1, needs a per-run token on every API call, checks the
Host header, and never returns the web trigger url or token from .intent/config.json.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import sources  # noqa: E402

STATIC = HERE / "static"
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}
MAX_BODY = 64_000
MAX_CONTEXT = 8000


class State:
    def __init__(self, repo: sources.Repo, token: str, port: int, issue: str | None):
        self.repo = repo
        self.token = token
        self.port = port
        self.issue = issue
        self.rechecks: dict[str, dict] = {}
        self.recheck_lock = threading.Lock()
        self.running: str | None = None

    def secrets_to_hide(self) -> list[str]:
        url, tok = sources.secret_config(self.repo.intent)
        return [s for s in (url, tok) if s]


def scrub(text: str, hidden: list[str]) -> str:
    for s in hidden:
        if s and len(s) >= 4:
            text = text.replace(s, "[hidden]")
    return text


def run_recheck(state: State, rid: str) -> None:
    started = time.monotonic()
    entry = state.rechecks[rid]
    try:
        repo = state.repo
        checker = sources.load_checker(repo.path)
        if checker is None:
            raise RuntimeError("Intent's checker is not installed in .intent/checker/ (run checker/install.py).")
        spec = checker._load_spec(repo.intent / "spec.json")
        if spec is None:
            raise RuntimeError("No usable .intent/spec.json: build a spec in the Intent panel in Jira first.")
        config = checker._load_config(repo.path)
        config.pop("url", None)
        config.pop("token", None)
        if not sources.ollama_up(config["ollama"]):
            raise RuntimeError("Ollama is not running. Start it (open the Ollama app, or run `ollama serve`) "
                               "and try again.")
        base = sources.read_text(repo.intent / "base")
        diff, incomplete = checker.collect_diff(repo.path, base or None)
        if not diff.strip():
            raise RuntimeError("There are no code changes to check.")
        mode = config["mode"]
        folder = repo.intent / "checker"
        prompt = checker.load_prompt("legacy" if mode == "legacy" else "line_reason" if mode == "line_reason"
                                     else "line", folder)
        reason_prompt = checker.load_prompt("line_reason", folder) if mode == "agree" else None
        results = checker.run_check(spec, diff, incomplete, prompt, config["model"], url=config["ollama"],
                                    mode=mode, reason_prompt=reason_prompt)
        entry.update({"state": "done", "results": results, "model": config["model"], "mode": mode,
                      "specCreatedAt": spec["createdAt"], "incomplete": incomplete})
    except Exception as e:
        entry.update({"state": "failed", "error": scrub(str(e) or type(e).__name__, state.secrets_to_hide())})
    finally:
        entry["seconds"] = round(time.monotonic() - started, 2)
        with state.recheck_lock:
            state.running = None


def post_context(state: State, text: str) -> tuple[int, dict]:
    url, token = sources.secret_config(state.repo.intent)
    if not url or not token:
        return 400, {"ok": False, "error": "This repository has no Intent web trigger configured "
                                           "(run checker/install.py with --url and --token)."}
    spec = state.repo.spec()
    issue = state.issue or (spec or {}).get("issueKey")
    if not issue:
        return 400, {"ok": False, "error": "No issue: build a spec for this repository first."}
    body = json.dumps({"kind": "context", "issueKey": issue, "text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"x-intent-token": token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return 200, {"ok": True, "status": r.status}
    except urllib.error.HTTPError as e:
        msg = {400: "Jira rejected the text (empty body or over 8000 characters).",
               401: "The Intent token in .intent/config.json was refused.",
               404: "This issue has no Intent spec in Jira, so it cannot set its project's context."}
        return 502, {"ok": False, "error": msg.get(e.code, f"The web trigger answered {e.code}.")}
    except Exception as e:
        return 502, {"ok": False, "error": f"Could not reach Jira ({type(e).__name__})."}


def make_handler(state: State):
    class Handler(BaseHTTPRequestHandler):
        server_version = "IntentDashboard"
        sys_version = ""

        def log_message(self, fmt, *args):  # keep the terminal quiet; never log query strings
            pass

        def _headers(self, status: int, ctype: str, length: int, extra: dict | None = None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()

        def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
            self._headers(status, ctype, len(body), extra)
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, status: int, obj, etag: bool = False):
            body = scrub(json.dumps(obj, default=str), state.secrets_to_hide()).encode("utf-8")
            extra = {}
            if etag:
                tag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
                extra["ETag"] = tag
                if self.headers.get("If-None-Match") == tag:
                    self._headers(304, "application/json", 0, extra)
                    return
            self._send(status, body, "application/json; charset=utf-8", extra)

        def _error(self, status: int, text: str):
            self._send(status, text.encode("utf-8"), "text/plain; charset=utf-8")

        def _host_ok(self) -> bool:
            host = self.headers.get("Host", "")
            return host in (f"127.0.0.1:{state.port}", f"localhost:{state.port}")

        def _token_ok(self) -> bool:
            got = self.headers.get("X-Dashboard-Token", "")
            return hmac.compare_digest(got.encode("utf-8"), state.token.encode("utf-8"))

        def _static(self, rel: str):
            rel = urllib.parse.unquote(rel)
            target = (STATIC / rel).resolve()
            try:
                target.relative_to(STATIC.resolve())
            except ValueError:
                return self._error(404, "Not found")
            if not target.is_file():
                return self._error(404, "Not found")
            self._send(200, target.read_bytes(), TYPES.get(target.suffix, "application/octet-stream"))

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            if not self._host_ok():
                return self._error(403, "Forbidden host")
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if not path.startswith("/api/"):
                return self._error(404, "Not found")
            if not self._token_ok():
                return self._error(403, "Missing or wrong dashboard token")
            q = urllib.parse.parse_qs(parsed.query)
            issue = (q.get("issue") or [state.issue])[0] or None
            try:
                if path == "/api/overview":
                    return self._json(200, state.repo.overview(issue), etag=True)
                if path == "/api/diff":
                    return self._json(200, state.repo.diff_view(), etag=True)
                if path.startswith("/api/call/"):
                    try:
                        n = int(path.rsplit("/", 1)[1])
                    except ValueError:
                        return self._json(400, {"error": "bad call number"})
                    row = state.repo.call(n)
                    return self._json(200, row) if row else self._json(404, {"error": "no such call"})
                if path.startswith("/api/recheck/"):
                    entry = state.rechecks.get(path.rsplit("/", 1)[1])
                    if not entry:
                        return self._json(404, {"error": "no such re-check"})
                    out = dict(entry)
                    if out["state"] == "running":
                        out["seconds"] = round(time.monotonic() - out["_started"], 1)
                    out.pop("_started", None)
                    return self._json(200, out)
                if path == "/api/context/draft":
                    return self._json(200, {"text": sources.draft_context(state.repo.path)})
            except Exception as e:
                return self._json(500, {"error": scrub(f"{type(e).__name__}: {e}", state.secrets_to_hide())})
            return self._error(404, "Not found")

        def do_POST(self):
            if not self._host_ok():
                return self._error(403, "Forbidden host")
            path = urllib.parse.urlsplit(self.path).path
            if not path.startswith("/api/") or not self._token_ok():
                return self._error(403, "Missing or wrong dashboard token")
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                return self._json(413, {"error": "body too large"})
            raw = self.rfile.read(length) if length else b""
            if path == "/api/recheck":
                with state.recheck_lock:
                    if state.running:
                        return self._json(409, {"error": "a re-check is already running", "id": state.running})
                    rid = uuid.uuid4().hex[:12]
                    state.running = rid
                    state.rechecks[rid] = {"id": rid, "state": "running", "results": None, "seconds": 0,
                                           "error": None, "_started": time.monotonic()}
                threading.Thread(target=run_recheck, args=(state, rid), daemon=True).start()
                return self._json(200, {"id": rid})
            if path == "/api/context":
                try:
                    body = json.loads(raw.decode("utf-8") or "{}")
                except ValueError:
                    return self._json(400, {"ok": False, "error": "bad JSON"})
                text = body.get("text") if isinstance(body, dict) else None
                if not isinstance(text, str):
                    return self._json(400, {"ok": False, "error": "text must be a string"})
                if len(text) > MAX_CONTEXT:
                    return self._json(400, {"ok": False, "error": "text is over 8000 characters"})
                status, out = post_context(state, text)
                return self._json(status, out)
            return self._error(404, "Not found")

    return Handler


def make_server(repo_path: Path, port: int = 8765, issue: str | None = None, token: str | None = None,
                tries: int = 11):
    repo = sources.Repo(repo_path)
    token = token or secrets.token_urlsafe(24)
    last = None
    for p in range(port, port + tries):
        state = State(repo, token, p, issue)
        try:
            server = ThreadingHTTPServer(("127.0.0.1", p), make_handler(state))
        except OSError as e:
            last = e
            continue
        server.daemon_threads = True
        return server, state
    raise OSError(f"no free port from {port} to {port + tries - 1}: {last}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Intent build dashboard (local, read-only).")
    ap.add_argument("--repo", default=".", help="repository where Intent is installed (default: .)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true", help="do not open a browser")
    ap.add_argument("--issue", help="Jira issue key (default: spec.json issueKey)")
    args = ap.parse_args(argv)
    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        print(f"Not a folder: {repo}", file=sys.stderr)
        return 2
    server, state = make_server(repo, args.port, args.issue)
    url = f"http://127.0.0.1:{state.port}/?t={state.token}"
    print(f"Intent dashboard for {repo}\n  {url}\nPress Ctrl+C to stop.", flush=True)
    if not args.no_open:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
