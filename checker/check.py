#!/usr/bin/env python3
"""Intent checker: a Claude Code Stop hook that checks each spec decision with a local model.

Standard library only. It must never break a Claude Code session: every error path
exits 0 without blocking, and stdout carries nothing except a block decision.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

MAX_DIFF = 40_000
MAX_FILE = 50_000
MAX_EVIDENCE = 500
MAX_DECISIONS = 20
VERDICTS = ("followed", "violated", "unsure")
DEFAULT_MODEL = "qwen3.5:4b"
DEFAULT_OLLAMA = "http://localhost:11434"
UPLOAD_TIMEOUT = 10
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
ERROR_PREFIX = "checker error:"

EXCLUDED_DIRS = (".intent/", ".claude/")
EXCLUDED_NAMES = {"CLAUDE.md"}
LOCK_FILES = {
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock",
    "poetry.lock", "Pipfile.lock", "uv.lock", "pdm.lock", "Cargo.lock", "Gemfile.lock", "composer.lock",
    "go.sum", "mix.lock", "pubspec.lock", "Podfile.lock", "packages.lock.json", "flake.lock",
    "gradle.lockfile", "conan.lock",
}

VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": list(VERDICTS)},
        "evidence": {"type": "string"},
    },
    "required": ["verdict", "evidence"],
}


def _log(msg: str) -> None:
    print(f"intent checker: {msg}", file=sys.stderr)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "core.quotepath=off", *args],
        cwd=str(repo), capture_output=True, timeout=60,
    )


def _excluded(path: str) -> bool:
    p = path.replace("\\", "/")
    if p.startswith(EXCLUDED_DIRS) or p.rstrip("/") in (".intent", ".claude"):
        return True
    name = p.rsplit("/", 1)[-1]
    return name in EXCLUDED_NAMES or name in LOCK_FILES


def _decode_text(data: bytes) -> str | None:
    """Returns text, or None for binary content."""
    if b"\0" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _resolve_base(repo: Path, base: str | None) -> str:
    for candidate in (base, "HEAD"):
        if candidate and _git(repo, "rev-parse", "--verify", "--quiet", f"{candidate}^{{commit}}").returncode == 0:
            return candidate
    return EMPTY_TREE


def collect_diff(repo: Path, base: str | None) -> tuple[str, bool]:
    """Returns (diff, incomplete) of tracked changes since base plus untracked, non-ignored files."""
    repo = Path(repo)
    ref = _resolve_base(repo, base)
    incomplete = False
    parts: list[str] = []

    numstat = _git(repo, "diff", "--no-renames", "--numstat", "-z", ref)
    if numstat.returncode != 0:
        raise RuntimeError("git diff failed")
    for entry in numstat.stdout.split(b"\0"):
        if not entry:
            continue
        fields = entry.split(b"\t", 2)
        if len(fields) != 3:
            continue
        added, _deleted, raw_path = fields
        path = raw_path.decode("utf-8", "replace")
        if added == b"-" or _excluded(path):  # "-" marks a binary file
            continue
        out = _git(repo, "diff", "--no-renames", ref, "--", f":(literal){path}")
        text = out.stdout.decode("utf-8", "replace")
        if len(text) > MAX_FILE:
            incomplete = True
            continue
        if text:
            parts.append(text.rstrip("\n"))

    untracked = _git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    for raw_path in untracked.stdout.split(b"\0"):
        if not raw_path:
            continue
        path = raw_path.decode("utf-8", "replace")
        if _excluded(path):
            continue
        try:
            data = (repo / path).read_bytes()
        except OSError:
            continue
        text = _decode_text(data)
        if text is None:
            continue
        if len(text) > MAX_FILE:
            incomplete = True
            continue
        parts.append(f"+++ {path}\n{text.rstrip(chr(10))}")

    diff = "\n".join(parts)
    if diff:
        diff += "\n"
    if len(diff) > MAX_DIFF:
        diff = diff[:MAX_DIFF]
        incomplete = True
    return diff, incomplete


def _normalize(text: str) -> str:
    lines = []
    for line in text.splitlines():
        if line[:1] in ("+", "-", " "):
            line = line[1:]
        lines.append(line)
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def _evidence_in_diff(evidence: str, diff: str) -> bool:
    needle = _normalize(evidence)
    return bool(needle) and needle in _normalize(diff)


def _load_object(raw: str):
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        pass
    if not isinstance(raw, str):
        return None
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return json.loads(raw[start:end + 1])
    except ValueError:
        return None


def parse_verdict(raw: str, diff: str) -> dict:
    obj = _load_object(raw)
    if not isinstance(obj, dict):
        return {"verdict": "unsure", "evidence": ""}
    evidence = obj.get("evidence")
    evidence = evidence if isinstance(evidence, str) else ""
    verdict = obj.get("verdict")
    verdict = verdict.strip().lower() if isinstance(verdict, str) else ""
    if verdict not in VERDICTS:
        verdict = "unsure"
    if verdict == "violated" and not _evidence_in_diff(evidence, diff):
        verdict = "unsure"
    return {"verdict": verdict, "evidence": evidence[:MAX_EVIDENCE]}


def _opener_for(url: str):
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host in ("localhost", "127.0.0.1", "::1"):
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener()


def call_model(prompt: str, decision: str, diff: str, model: str, url: str, timeout: float) -> str:
    body = {
        "model": model,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "num_ctx": 16384},
        "format": VERDICT_SCHEMA,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": f"Decision: {decision}\n\nChanges:\n{diff}"},
        ],
    }
    endpoint = url.rstrip("/") + "/api/chat"
    req = urllib.request.Request(
        endpoint, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with _opener_for(endpoint).open(req, timeout=timeout) as res:
        data = json.loads(res.read().decode("utf-8"))
    content = data.get("message", {}).get("content") if isinstance(data, dict) else None
    if not isinstance(content, str):
        raise RuntimeError("model response has no message content")
    return content


def run_check(spec: dict, diff: str, incomplete: bool, prompt: str, model: str, call=call_model,
              url: str = DEFAULT_OLLAMA, budget_seconds: float = 240) -> list[dict]:
    started = time.monotonic()
    results = []
    for d in spec.get("decisions", []):
        remaining = budget_seconds - (time.monotonic() - started)
        if remaining <= 0:
            results.append({"id": d["id"], "verdict": "unsure", "evidence": f"{ERROR_PREFIX} time budget"})
            continue
        try:
            raw = call(prompt, d["text"], diff, model, url, remaining)
            result = parse_verdict(raw, diff)
        except Exception as e:  # any model failure becomes unsure, never a crash
            result = {"verdict": "unsure", "evidence": f"{ERROR_PREFIX} {type(e).__name__}: {e}"[:MAX_EVIDENCE]}
        if incomplete and result["verdict"] == "followed":
            result = {"verdict": "unsure", "evidence": result["evidence"]}
        results.append({"id": d["id"], **result})
    return results


def block_reason(spec: dict, results: list[dict]) -> str | None:
    violated = [r for r in results if r.get("verdict") == "violated"]
    if not violated:
        return None
    texts = {d.get("id"): d.get("text", "") for d in spec.get("decisions", [])}
    lines = [f"Intent check for {spec.get('issueKey', 'this issue')}: the changes appear to break "
             f"{'this agreed decision' if len(violated) == 1 else 'these agreed decisions'}."]
    for r in violated:
        lines.append(f"- [{r['id']}] {texts.get(r['id'], '')}")
        lines.append(f"  Evidence: {r.get('evidence', '')}")
    lines.append("Fix the code so it follows each decision, or explain to the developer why the "
                 "decision no longer applies.")
    return "\n".join(lines)


def upload(report: dict, url: str, token: str) -> bool:
    try:
        req = urllib.request.Request(
            url, data=json.dumps(report).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-intent-token": token}, method="POST",
        )
        with _opener_for(url).open(req, timeout=UPLOAD_TIMEOUT) as res:
            return 200 <= res.status < 300
    except urllib.error.HTTPError as e:
        _log(f"upload failed with status {e.code}")
    except Exception as e:
        _log(f"upload failed: {type(e).__name__}")
    return False


# ---------- main ----------

def _load_spec(path: Path) -> dict | None:
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(spec, dict):
        return None
    if not isinstance(spec.get("issueKey"), str) or not isinstance(spec.get("createdAt"), str):
        return None
    decisions = spec.get("decisions")
    if not isinstance(decisions, list) or not decisions:
        return None
    clean = []
    for d in decisions[:MAX_DECISIONS]:
        if not isinstance(d, dict) or not isinstance(d.get("id"), str) or not d["id"]:
            return None
        if not isinstance(d.get("text"), str):
            return None
        clean.append({"id": d["id"], "text": d["text"], "source": d.get("source", "")})
    return {**spec, "decisions": clean}


def _load_config(root: Path) -> dict:
    config: dict = {}
    try:
        loaded = json.loads((root / ".intent" / "config.json").read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            config = loaded
    except (OSError, ValueError):
        pass
    for key, env in (("url", "INTENT_URL"), ("token", "INTENT_TOKEN"), ("model", "INTENT_MODEL"),
                     ("ollama", "INTENT_OLLAMA")):
        if os.environ.get(env):
            config[key] = os.environ[env]
    return {
        "url": config.get("url") or "",
        "token": config.get("token") or "",
        "model": config.get("model") or DEFAULT_MODEL,
        "ollama": config.get("ollama") or DEFAULT_OLLAMA,
    }


def _record_base(root: Path) -> int:
    out = _git(root, "rev-parse", "HEAD")
    if out.returncode != 0:
        return 0
    (root / ".intent").mkdir(exist_ok=True)
    (root / ".intent" / "base").write_text(out.stdout.decode().strip() + "\n", encoding="utf-8")
    return 0


def _read_hook(stdin) -> dict | None:
    """Returns the hook input, or None when it cannot be read as a JSON object."""
    try:
        data = json.loads((stdin or sys.stdin).read() or "{}")
    except (ValueError, OSError):
        return None
    return data if isinstance(data, dict) else None


def _run(argv: list[str], stdin) -> int:
    if "--record-base" in argv:
        return _record_base(Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()))

    hook = _read_hook(stdin)
    can_block = hook is not None and hook.get("stop_hook_active") is not True
    hook = hook or {}
    cwd = hook.get("cwd") if isinstance(hook.get("cwd"), str) else None
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd or os.getcwd())
    os.chdir(root)
    intent = root / ".intent"
    spec = _load_spec(intent / "spec.json")
    if spec is None:
        return 0

    base = None
    try:
        base = (intent / "base").read_text(encoding="utf-8").strip() or None
    except OSError:
        pass
    diff, incomplete = collect_diff(root, base)
    if not diff.strip():
        return 0

    prompt_path = Path(__file__).resolve().parent / "prompt.txt"
    try:
        prompt = prompt_path.read_text(encoding="utf-8")
    except OSError:
        _log(f"missing {prompt_path}")
        return 0

    config = _load_config(root)
    digest = hashlib.sha256(json.dumps(
        {"decisions": spec["decisions"], "diff": diff, "prompt": prompt, "model": config["model"]},
        sort_keys=True,
    ).encode("utf-8")).hexdigest()
    try:
        if (intent / "last").read_text(encoding="utf-8").strip() == digest:
            return 0
    except OSError:
        pass

    results = run_check(spec, diff, incomplete, prompt, config["model"], url=config["ollama"])
    report = {
        "issueKey": spec["issueKey"],
        "specCreatedAt": spec["createdAt"],
        "model": config["model"],
        "checkedAt": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "results": results,
    }
    (intent / "result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if not any(r["evidence"].startswith(ERROR_PREFIX) for r in results):
        (intent / "last").write_text(digest + "\n", encoding="utf-8")

    if config["url"] and config["token"]:
        upload(report, config["url"], config["token"])

    reason = block_reason(spec, results)
    if reason and can_block:
        sys.stdout.write(json.dumps({"decision": "block", "reason": reason}) + "\n")
    return 0


def main(argv: list[str] | None = None, stdin=None) -> int:
    try:
        return _run(sys.argv[1:] if argv is None else list(argv), stdin)
    except Exception as e:  # never break a Claude Code session
        _log(f"{type(e).__name__}: {e}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
