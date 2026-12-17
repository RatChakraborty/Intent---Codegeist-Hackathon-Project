"""Shared pytest setup: put checker/ and eval/ on sys.path, plus offline helpers."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CHECKER = ROOT / "checker"
EVAL = ROOT / "eval"
for p in (CHECKER, EVAL):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


# ---------------------------------------------------------------- git repos
GIT_ENV = {
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
    "GIT_CONFIG_NOSYSTEM": "1",
}


def git(repo: Path, *args: str) -> str:
    env = {**os.environ, **GIT_ENV, "HOME": str(repo)}
    out = subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True, text=True, check=True)
    return out.stdout


class Repo:
    def __init__(self, path: Path):
        self.path = path

    def write(self, rel: str, content: str | bytes) -> Path:
        p = self.path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8")
        return p

    def git(self, *args: str) -> str:
        return git(self.path, *args)

    def commit(self, msg: str = "c") -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)
        return self.head()

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").strip()


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.name", "Test")
    git(path, "config", "user.email", "test@example.com")
    git(path, "config", "commit.gpgsign", "false")
    r = Repo(path)
    r.write("app.py", "def handler():\n    return 1\n")
    r.commit("initial")
    return r


# ---------------------------------------------------------------- stub HTTP server
class Stub:
    """A local HTTP server that records requests. `responder(path, headers, body)` -> (status, obj)."""

    def __init__(self, responder):
        self.requests: list[dict] = []
        self.responder = responder
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # keep test output quiet
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                try:
                    body = json.loads(raw.decode("utf-8")) if raw else None
                except Exception:
                    body = raw.decode("utf-8", "replace")
                rec = {"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body}
                stub.requests.append(rec)
                status, obj = stub.responder(self.path, rec["headers"], body)
                data = json.dumps(obj).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_PUT = do_POST

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def ollama_reply(verdict: str, evidence: str = "") -> dict:
    return {
        "model": "stub",
        "created_at": "2026-12-16T00:00:00Z",
        "message": {"role": "assistant", "content": json.dumps({"verdict": verdict, "evidence": evidence})},
        "done": True,
    }


class ModelStub(Stub):
    """Fake Ollama. `verdicts` maps a substring of the decision text to (verdict, evidence)."""

    def __init__(self):
        self.verdicts: dict[str, tuple[str, str]] = {}
        self.default = ("followed", "")

        def respond(path, headers, body):
            user = ""
            try:
                user = next(m["content"] for m in body["messages"] if m["role"] == "user")
            except Exception:
                pass
            for key, (v, e) in self.verdicts.items():
                if key in user.split("\n\nChanges:\n")[0]:
                    return 200, ollama_reply(v, e)
            return 200, ollama_reply(*self.default)

        super().__init__(respond)

    @property
    def calls(self) -> int:
        return sum(1 for r in self.requests if r["path"].startswith("/api/chat"))


@pytest.fixture
def model_stub():
    s = ModelStub()
    yield s
    s.close()


@pytest.fixture
def upload_stub():
    s = Stub(lambda path, headers, body: (200, {"ok": True}))
    yield s
    s.close()


def free_port() -> int:
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
