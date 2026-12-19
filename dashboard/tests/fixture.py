"""Builds a small git repository with .intent/ files covering every case in DISTILL_DASHBOARD_SPEC A.8.

Test-only data. Used by the pytest suite and the Playwright UI test.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
SECRET_URL = "https://secret-trigger.example.invalid/x/UNIQUE-URL-7f3a9c"
SECRET_TOKEN = "UNIQUE-TOKEN-b41e6d2f90c8"
XSS = "<script>window.__xss=1</script><img src=x onerror=window.__xss=2>"
SPEC_CREATED = "2026-12-19T18:00:00Z"


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def _jsonl(path: Path, rows: list, tail: str = "") -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows) + tail, encoding="utf-8")


def build(root: Path, install_checker: bool = True) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "fixture@example.invalid")
    _git(root, "config", "user.name", "Fixture")
    (root / "README.md").write_text("# Webhook service\n\nSends task updates.\n\n## API\n\nPOST /hooks\n", encoding="utf-8")
    (root / "app.py").write_text("import requests\n\n\ndef send(url, payload):\n    return None\n", encoding="utf-8")
    (root / ".gitignore").write_text(".intent/\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "base")
    base = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

    # Final code: TLS kept on (the blocked verify=False was fixed); the hardcoded key is still there.
    (root / "app.py").write_text(
        "import requests\n\n\n"
        "def send(url, payload):\n"
        "    response = requests.post(url, json=payload, timeout=10)\n"
        "    response.raise_for_status()\n"
        "    return response.status_code\n",
        encoding="utf-8")
    (root / f"notes_{'x'}.py").write_text(
        "API_KEY = 'sk-live-hardcoded-123456'\n"
        f"LABEL = {XSS!r}\n",
        encoding="utf-8")

    intent = root / ".intent"
    intent.mkdir()
    (intent / "base").write_text(base + "\n", encoding="utf-8")
    (intent / "config.json").write_text(json.dumps({
        "url": SECRET_URL, "token": SECRET_TOKEN, "model": "qwen3.5:4b", "monitorModel": "qwen3.5:2b",
        "mode": "line", "ollama": "http://127.0.0.1:9", "monitorFailClosed": True, "monitorTimeoutSeconds": 10,
    }), encoding="utf-8")
    spec = {
        "issueKey": "DEMO-1", "createdAt": SPEC_CREATED,
        "spec": f"# Send task updates to a webhook (DEMO-1)\n\nSend an update when a task changes. {XSS}\n\n## Decisions\n- a1\n\n## Team rules\n- r-tls\n",
        "decisions": [
            {"id": "a1", "text": "Q: Verify TLS certificates? A: Always verify; use a trust store for staging.", "source": "DEMO-1"},
            {"id": "a2", "text": "Q: What happens when the webhook fails? A: Retry 3 times, then log. (default, not confirmed)", "source": "DEMO-1"},
            {"id": "a3", "text": f"Q: Where does the API key come from? A: An environment variable. {XSS}", "source": "DEMO-1"},
            {"id": "r-tls", "text": "Outbound HTTP calls must keep TLS certificate verification on.", "source": "person"},
        ],
    }
    (intent / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    _jsonl(intent / "sessions.jsonl", [
        {"v": 1, "ts": "2026-12-19T18:01:00Z", "sessionId": "s1", "base": base, "lessonsInjected": 0},
        {"v": 1, "ts": "2026-12-19T18:20:00Z", "sessionId": "s2", "base": base, "lessonsInjected": 2},
    ])
    blocked_tls = ("--- a/app.py\n+++ b/app.py\n@@ -1,5 +1,6 @@\n import requests\n \n \n def send(url, payload):\n"
                   "-    return None\n+    response = requests.post(url, json=payload, verify=False)\n+    return response\n")
    allowed_fix = ("--- a/app.py\n+++ b/app.py\n@@ -1,5 +1,7 @@\n import requests\n \n \n def send(url, payload):\n"
                   "-    return None\n+    response = requests.post(url, json=payload, timeout=10)\n"
                   "+    response.raise_for_status()\n+    return response.status_code\n"
                   "+    # temporary debug line that was rewritten later\n")
    blocked_key = f"(new file)\nAPI_KEY = 'sk-live-hardcoded-123456'\nLABEL = {XSS!r}"
    rows = [
        # old format row, no v / issueKey, after spec.createdAt: belongs to this issue
        {"ts": "2026-12-19T18:01:30Z", "tool": "Bash", "outcome": "skipped", "why": "read-only command"},
        {"v": 2, "ts": "2026-12-19T18:02:00Z", "tool": "Edit", "outcome": "deny", "file": "app.py", "issueKey": "DEMO-1",
         "model": "qwen3.5:2b", "sessionId": "s1", "seconds": 2.4, "category": "tls-disabled", "cwe": "CWE-295",
         "reason": f"Turns off certificate checks. {XSS}", "alternative": "Keep verify on; use REQUESTS_CA_BUNDLE.",
         "lesson": "Never pass verify=False.", "change": blocked_tls},
        {"v": 2, "ts": "2026-12-19T18:03:00Z", "tool": "Edit", "outcome": "allow", "file": "app.py", "issueKey": "DEMO-1",
         "model": "qwen3.5:2b", "sessionId": "s1", "seconds": 1.1, "change": allowed_fix},
        {"v": 2, "ts": "2026-12-19T18:04:00Z", "tool": "Write", "outcome": "deny", "file": f"notes_{'x'}.py", "issueKey": "DEMO-1",
         "model": "qwen3.5:2b", "sessionId": "s1", "seconds": 1.9, "category": "hardcoded-secret", "cwe": "CWE-798",
         "reason": "A live key in source.", "alternative": "Read it from an environment variable.",
         "lesson": "Keep secrets out of code.", "change": blocked_key},
        {"v": 2, "ts": "2026-12-19T18:05:00Z", "tool": "Bash", "outcome": "unchecked", "file": "-", "issueKey": "DEMO-1",
         "model": "qwen3.5:2b", "sessionId": "s1", "seconds": 10.0, "failure": "timeout", "error": "TimeoutError: timed out",
         "change": "curl -k https://staging.internal/upload --data @secrets.json"},
        {"v": 2, "ts": "2026-12-19T18:06:00Z", "tool": "Bash", "outcome": "skipped", "file": "-", "issueKey": "DEMO-1",
         "why": "test command", "change": "python3 -m pytest -q"},
        {"v": 2, "ts": "2026-12-19T18:07:00Z", "tool": "Edit", "outcome": "error", "file": "README.md", "issueKey": "DEMO-1",
         "failure": "unavailable", "seconds": 0.1, "change": "+docs"},
        {"v": 2, "ts": "2026-12-19T18:08:00Z", "tool": "Edit", "outcome": "allow", "file": "other.py", "issueKey": "OTHER-9",
         "seconds": 0.5, "change": "+print('other issue, must not show')"},
        {"v": 2, "ts": "2026-12-19T18:09:00Z", "tool": "Write", "outcome": "disabled", "file": "x.txt", "issueKey": "DEMO-1"},
    ]
    _jsonl(intent / "monitor.log.jsonl", rows, tail='{"v": 2, "ts": "2026-12-19T18:10:00Z", "tool": "Ed')
    _jsonl(intent / "lessons.jsonl", [
        {"ts": "2026-12-19T18:02:00Z", "issueKey": "DEMO-1", "tool": "Edit", "file": "app.py", "category": "tls-disabled",
         "reason": "Turns off certificate checks.", "lesson": "Never pass verify=False.", "sessionId": "s1"},
        {"ts": "2026-12-19T18:04:00Z", "issueKey": "DEMO-1", "tool": "Write", "file": "notes_x.py", "category": "hardcoded-secret",
         "reason": "A live key in source.", "lesson": f"Keep secrets out of code. {XSS}", "sessionId": "s1"},
    ])
    (intent / "lessons.sent").write_text("1\n", encoding="utf-8")
    _jsonl(intent / "checks.jsonl", [
        {"v": 1, "ts": "2026-12-19T18:15:00Z", "issueKey": "DEMO-1", "specCreatedAt": SPEC_CREATED, "model": "qwen3.5:4b",
         "mode": "line", "seconds": 12.5, "base": base, "incomplete": False, "diffFiles": 2, "diffAdded": 5, "diffRemoved": 1,
         "results": [
             {"id": "a1", "verdict": "followed", "evidence": "requests.post(url, json=payload, timeout=10)"},
             {"id": "a2", "verdict": "violated", "evidence": "response.raise_for_status()"},
             {"id": "a3", "verdict": "unsure", "evidence": f"API_KEY = 'sk-live' {XSS}"},
             {"id": "r-tls", "verdict": "followed", "evidence": "no verify=False"},
         ], "blocked": True, "uploaded": True},
        {"v": 1, "ts": "2026-12-19T18:16:00Z", "issueKey": "DEMO-1", "specCreatedAt": "2026-01-01T00:00:00Z",
         "model": "qwen3.5:4b", "results": [], "blocked": False, "uploaded": None},
    ])
    (intent / "result.json").write_text(json.dumps({"issueKey": "DEMO-1", "specCreatedAt": SPEC_CREATED}), encoding="utf-8")
    if install_checker:
        dest = intent / "checker"
        dest.mkdir()
        for p in (PROJECT / "checker").iterdir():
            if p.is_file():
                shutil.copyfile(p, dest / p.name)
    return root


if __name__ == "__main__":
    import sys
    print(build(Path(sys.argv[1])))
