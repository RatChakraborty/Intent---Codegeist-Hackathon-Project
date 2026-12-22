"""Fixtures: a small real git repository with Intent installed and .intent/ files covering every case."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1]
ROOT = DASH.parent
sys.path.insert(0, str(DASH))

SECRET_URL = "https://example.invalid/x1/webtrigger-SECRET-URL-7f3a9c"
SECRET_TOKEN = "TOKEN-must-never-appear-91c0e2b7d4"
XSS = "<script>alert('x')</script>"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _udiff_add(path: str, lines: list[str]) -> str:
    return "\n".join([f"--- a/{path}", f"+++ b/{path}", "@@ -1,1 +1,%d @@" % len(lines)] + ["+" + l for l in lines])


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "svc"
    (r / "app").mkdir(parents=True)
    _git(r.parent, "init", "-q", str(r))
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "user.email", "test@example.com")
    (r / "README.md").write_text("# svc\n\nA test service.\n\n## API\n\n`GET /tasks` lists tasks.\n")
    (r / "app" / "main.py").write_text("def main():\n    return 1\n")
    _git(r, "add", "-A")
    _git(r, "commit", "-qm", "init")
    base = _git(r, "rev-parse", "HEAD")

    intent = r / ".intent"
    shutil.copytree(ROOT / "checker", intent / "checker", ignore=shutil.ignore_patterns("__pycache__"))
    (intent / "config.json").write_text(json.dumps({
        "url": SECRET_URL, "token": SECRET_TOKEN, "model": "qwen3.5:4b", "monitorModel": "qwen3.5:2b",
        "ollama": "http://127.0.0.1:9", "mode": "line"}))
    (intent / "base").write_text(base + "\n")
    created = "2026-12-20T10:00:00Z"
    (intent / "spec.json").write_text(json.dumps({
        "issueKey": "DEMO-1", "createdAt": created,
        "spec": f"# Send updates {XSS} (DEMO-1)\n\nPOST updates to a webhook.\n\n## Decisions\n\n- a1 ...\n",
        "decisions": [
            {"id": "a1", "text": "Q: TLS? A: Keep verification on.", "source": "DEMO-1"},
            {"id": "a2", "text": f"Q: Key? A: From the environment {XSS} (default, not confirmed)", "source": "DEMO-1"},
            {"id": "b1", "text": "Every endpoint checks permissions and denies by default.", "source": "baseline"},
        ]}))
    (intent / "sessions.jsonl").write_text(
        json.dumps({"v": 1, "ts": "2026-12-20T10:01:00Z", "sessionId": "s1", "base": base, "lessonsInjected": 0}) + "\n" +
        json.dumps({"v": 1, "ts": "2026-12-20T10:30:00Z", "sessionId": "s2", "base": base, "lessonsInjected": 1}) + "\n")

    fixed_bad = ["ctx.verify_mode = ssl.CERT_NONE  # off", "API_KEY = 'sk_live_hardcoded_key'"]
    kept_bad = ["password = request.args['password_plain_text']"]
    good = ["ctx = ssl.create_default_context(cafile=bundle)", "key = os.environ['NOTIFY_API_KEY']"]
    rows = [
        {"ts": "2026-12-20T10:01:30Z", "tool": "Bash", "outcome": "skipped", "why": "read-only command"},  # old format
        {"v": 2, "ts": "2026-12-20T10:02:00Z", "tool": "Write", "outcome": "deny", "file": "app/hook.py",
         "issueKey": "DEMO-1", "sessionId": "s1", "seconds": 1.2, "category": "tls-disabled", "cwe": "CWE-295",
         "reason": f"Turns off TLS {XSS}", "alternative": "Keep verification on", "lesson": "Never disable TLS",
         "change": _udiff_add("app/hook.py", fixed_bad)},
        {"v": 2, "ts": "2026-12-20T10:03:00Z", "tool": "Write", "outcome": "allow", "file": "app/hook.py",
         "issueKey": "DEMO-1", "sessionId": "s1", "seconds": 0.8, "change": "(new file)\n" + "\n".join(good)},
        {"v": 2, "ts": "2026-12-20T10:04:00Z", "tool": "Edit", "outcome": "deny", "file": f"app/{XSS}.py",
         "issueKey": "DEMO-1", "sessionId": "s1", "seconds": 1.0, "category": "secret-in-code", "cwe": "CWE-798",
         "reason": "plain password", "alternative": "hash it", "lesson": "hash passwords",
         "change": _udiff_add("app/auth.py", kept_bad)},
        {"v": 2, "ts": "2026-12-20T10:05:00Z", "tool": "Edit", "outcome": "unchecked", "file": "app/other.py",
         "issueKey": "DEMO-1", "sessionId": "s1", "failure": "timeout", "error": "TimeoutError", "seconds": 10.0,
         "change": _udiff_add("app/other.py", ["dangerous_call(user_input_value)"])},
        {"v": 2, "ts": "2026-12-20T10:06:00Z", "tool": "Bash", "outcome": "skipped", "file": "-", "why": "test command",
         "issueKey": "DEMO-1", "sessionId": "s1", "change": "python3 -m pytest -q"},
        {"v": 2, "ts": "2026-12-20T10:07:00Z", "tool": "Write", "outcome": "allow", "file": "app/x.py",
         "issueKey": "OTHER-9", "sessionId": "s1", "seconds": 0.5, "change": "(new file)\nother_issue_line = 1"},
    ]
    text = "\n".join(json.dumps(r) for r in rows) + '\n{"ts": "2026-12-20T10:08:00Z", "tool": "Wri'  # cut-off line
    (intent / "monitor.log.jsonl").write_text(text)
    (intent / "lessons.jsonl").write_text(
        json.dumps({"ts": "2026-12-20T10:02:00Z", "issueKey": "DEMO-1", "tool": "Write", "file": "app/hook.py",
                    "category": "tls-disabled", "reason": "TLS off", "lesson": "Never disable TLS", "sessionId": "s1"}) + "\n" +
        json.dumps({"ts": "2026-12-20T10:04:00Z", "issueKey": "DEMO-1", "tool": "Edit", "file": "app/auth.py",
                    "category": "secret-in-code", "reason": "pw", "lesson": "hash passwords", "sessionId": "s1"}) + "\n")
    (intent / "lessons.sent").write_text("1\n")
    (intent / "checks.jsonl").write_text(
        json.dumps({"v": 1, "ts": "2026-12-20T09:00:00Z", "issueKey": "DEMO-1", "specCreatedAt": "2026-12-19T00:00:00Z",
                    "model": "qwen3.5:4b", "results": [{"id": "a1", "verdict": "violated", "evidence": "old"}]}) + "\n" +
        json.dumps({"v": 1, "ts": "2026-12-20T10:20:00Z", "issueKey": "DEMO-1", "specCreatedAt": created,
                    "model": "qwen3.5:4b", "mode": "line", "seconds": 12.5, "blocked": False, "uploaded": True,
                    "results": [{"id": "a1", "verdict": "followed", "evidence": "create_default_context"},
                                {"id": "a2", "verdict": "unsure", "evidence": "checker error: timeout"},
                                {"id": "b1", "verdict": "violated", "evidence": f"no check {XSS}"}]}) + "\n")

    # the final code: the allowed rewrite, plus a blocked line that made it in another way
    (r / "app" / "hook.py").write_text("import ssl\n" + "\n".join(good) + "\n")
    (r / "app" / "auth.py").write_text("\n".join(kept_bad) + "\n")
    with (r / "app" / "main.py").open("a") as f:
        f.write("print('changed line here')\n")
    (r / ".gitignore").write_text(".intent/\n")
    return r
