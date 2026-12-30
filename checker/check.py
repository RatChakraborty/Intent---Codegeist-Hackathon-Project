#!/usr/bin/env python3
"""Intent checker: a Claude Code Stop hook that checks each spec decision with a local model.

Standard library only. It must never break a Claude Code session: every error path
exits 0 without blocking, and stdout carries nothing except a block decision.
"""
from __future__ import annotations

import codecs
import hashlib
import json
import os
import re
import ssl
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
MODES = ("line", "line_reason", "agree", "legacy")
DEFAULT_MODE = "line"
MIN_OLLAMA = (0, 31, 2)  # older versions can ignore the format schema (ollama/ollama#14645)
PROMPT_FILES = {"line": "prompt.txt", "line_reason": "prompt.line_reason.txt", "legacy": "prompt.legacy.txt"}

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


# The developer's git settings (colors, difftastic, no prefixes) must not change the diff the Checker parses.
_PLAIN_DIFF = ("--no-color", "--no-ext-diff", "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/")


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    if args[:1] == ("diff",):
        args = ("diff", *_PLAIN_DIFF, *args[1:])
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


def _untracked_text(path: Path) -> tuple[str | None, bool]:
    """Returns (text, too large) for an untracked file; text is None for binary content.

    A symlink gives the path it points to, as git does for a tracked one. Its target can be outside the
    repository, and evidence from the diff is uploaded to Jira."""
    if path.is_symlink():
        return os.readlink(path), False
    limit = MAX_FILE * 4  # a UTF-8 character takes at most 4 bytes
    with path.open("rb") as f:
        data = f.read(limit + 1)
    if len(data) <= limit:
        text = _decode_text(data)
        return text, text is not None and len(text) > MAX_FILE
    if b"\0" in data[:8192]:
        return None, False
    try:
        codecs.getincrementaldecoder("utf-8")().decode(data)  # the cut may fall inside a character
    except UnicodeDecodeError:
        return None, False
    return "", True


def _resolve_base(repo: Path, base: str | None) -> str:
    for candidate in (base, "HEAD"):
        if candidate and _git(repo, "rev-parse", "--verify", "--quiet", f"{candidate}^{{commit}}").returncode == 0:
            return candidate
    return EMPTY_TREE


def collect_diff(repo: Path, base: str | None) -> tuple[str, bool]:
    """Returns (diff, incomplete) of tracked changes since base plus untracked, non-ignored files.

    When repo is a folder inside a larger git repository, both cover only that folder. --relative gives
    paths from the folder, as git ls-files does; without it they start at the top of the repository."""
    repo = Path(repo)
    ref = _resolve_base(repo, base)
    incomplete = False
    parts: list[str] = []

    numstat = _git(repo, "diff", "--relative", "--no-renames", "--numstat", "-z", ref)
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
        out = _git(repo, "diff", "--relative", "--no-renames", ref, "--", f":(literal){path}")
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
            text, too_large = _untracked_text(repo / path)
        except OSError:
            continue
        if text is None:
            continue
        if too_large:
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
    """True when the evidence appears in the diff, either whole or line by line."""
    needle = _normalize(evidence)
    if not needle:
        return False
    haystack = _normalize(diff)
    if needle in haystack:
        return True
    parts = [_normalize(line) for line in evidence.splitlines()]
    parts = [part for part in parts if part]
    return bool(parts) and all(part in haystack for part in parts)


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
    verdict = verdict if isinstance(verdict, str) else ""
    if verdict not in VERDICTS:
        verdict = "unsure"
    if verdict == "violated" and not _evidence_in_diff(evidence, diff):
        verdict = "unsure"
    return {"verdict": verdict, "evidence": evidence[:MAX_EVIDENCE]}


SYSTEM_CA_FILE = "/etc/ssl/cert.pem"  # ships with macOS


def _ssl_context() -> ssl.SSLContext:
    """The default context. Python from python.org on macOS has no certificates until someone runs its
    "Install Certificates" script, and then every upload fails, so use the system's file there."""
    context = ssl.create_default_context()
    paths = ssl.get_default_verify_paths()
    if not (paths.cafile or paths.capath or context.cert_store_stats()["x509_ca"]) \
            and os.path.exists(SYSTEM_CA_FILE):
        context.load_verify_locations(SYSTEM_CA_FILE)
    return context


def _opener_for(url: str):
    parsed = urllib.parse.urlparse(url)
    handlers: list = []
    if parsed.scheme == "https":
        handlers.append(urllib.request.HTTPSHandler(context=_ssl_context()))
    if (parsed.hostname or "").lower() in ("localhost", "127.0.0.1", "::1"):
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def _chat(body: dict, url: str, timeout: float) -> str:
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


def _chat_body(model: str, prompt: str, user: str, schema: dict) -> dict:
    return {
        "model": model,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "num_ctx": 16384},
        "format": schema,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": user},
        ],
    }


def call_model(prompt: str, decision: str, diff: str, model: str, url: str, timeout: float) -> str:
    """Legacy mode: asks for {verdict, evidence} about the raw diff."""
    body = _chat_body(model, prompt, f"Decision: {decision}\n\nChanges:\n{diff}", VERDICT_SCHEMA)
    return _chat(body, url, timeout)


# ---------- line modes: numbered diff lines, the model answers with a line number ----------

def _diff_lines(diff: str) -> list[str]:
    """Splits a diff where git does, at newlines only.

    str.splitlines also breaks at form feeds, U+2028 and other characters that can sit inside a line of
    code. The extra lines do not fit the hunk's line counts, and the rest of the hunk would be dropped."""
    lines = diff.split("\n")
    if lines[-1] == "":
        lines.pop()
    return [line[:-1] if line.endswith("\r") else line for line in lines]


def number_diff(diff: str) -> tuple[str, dict[int, str]]:
    """Numbers the content lines of a diff for the model.

    Returns (text shown to the model, {number: line with its +, - or space marker}).
    Git headers are left out; each file starts with "File: <path>". Lines of untracked
    files (appended as "+++ <path>" and raw contents) are shown and stored as "+" lines.
    """
    out: list[str] = []
    lines: dict[int, str] = {}
    n = 0
    state = "between"  # between | header | hunk | untracked
    old_left = new_left = 0
    old_path = ""

    def add(line: str) -> None:
        nonlocal n
        n += 1
        lines[n] = line
        out.append(f"{n:>4} {line}")

    for raw in _diff_lines(diff):
        if state == "hunk":
            marker = raw[:1]
            if marker in (" ", "-", "+", "") and (old_left > 0 or new_left > 0):
                if marker in (" ", ""):
                    old_left -= 1
                    new_left -= 1
                    add(" " + raw[1:])
                elif marker == "-":
                    old_left -= 1
                    add(raw)
                else:
                    new_left -= 1
                    add(raw)
                continue
            if raw.startswith("\\"):
                continue
            state = "between"
        if raw.startswith("diff --git ") and state != "untracked":  # collect_diff puts untracked files last
            state = "header"
            continue
        if state == "header":
            if raw.startswith("--- "):
                old_path = raw[4:]
            elif raw.startswith("+++ "):
                path = raw[4:] if raw[4:] != "/dev/null" else old_path
                out.append(f"File: {path[2:] if path.startswith(('a/', 'b/')) else path}")
            if not raw.startswith("@@"):
                continue
        if raw.startswith("@@") and state != "untracked":
            m = re.match(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@", raw)
            if m:
                old_left = int(m.group(1) if m.group(1) is not None else 1)
                new_left = int(m.group(2) if m.group(2) is not None else 1)
                state = "hunk"
            continue
        if state in ("between", "untracked") and raw.startswith("+++ "):
            out.append(f"File: {raw[4:]}")
            state = "untracked"
            continue
        if state == "untracked":
            add("+" + raw)
    return "\n".join(out), lines


def line_schema(n: int, reason: bool = False) -> dict:
    """Schema for line modes. "line" comes before "verdict" so the model picks a line first."""
    props: dict = {"line": {"type": "integer", "minimum": 0, "maximum": n}}
    if reason:
        props["code_does"] = {"type": "string"}
    props["verdict"] = {"type": "string", "enum": list(VERDICTS)}
    return {"type": "object", "properties": props, "required": list(props)}


def call_line_model(prompt: str, decision: str, numbered: str, n: int, model: str, url: str,
                    timeout: float, reason: bool = False) -> str:
    schema = line_schema(n, reason)
    user = (f"Decision: {decision}\n\nChanges:\n{numbered}\n\n"
            f"Answer as JSON matching: {json.dumps(schema)}")
    return _chat(_chat_body(model, prompt, user, schema), url, timeout)


def parse_line_verdict(raw: str, lines: dict[int, str], diff: str) -> dict:
    """Reads {line, verdict}. Evidence is the text of that line.

    "violated" stands only for a + or - line; "followed" needs a line. Output without an
    integer "line" is read the legacy way ({verdict, evidence}) with parse_verdict.
    """
    obj = _load_object(raw)
    if not isinstance(obj, dict):
        return {"verdict": "unsure", "evidence": ""}
    line = obj.get("line")
    if isinstance(line, bool) or not isinstance(line, int):
        return parse_verdict(raw, diff)
    verdict = obj.get("verdict")
    if verdict not in VERDICTS:
        verdict = "unsure"
    text = lines.get(line, "")
    if verdict == "violated" and not text.startswith(("+", "-")):
        verdict = "unsure"
    if verdict == "followed" and not text:
        verdict = "unsure"
    return {"verdict": verdict, "evidence": text[1:].strip()[:MAX_EVIDENCE]}


def _combine(a: dict, b: dict) -> dict:
    """agree mode: the same verdict stands; any disagreement is unsure."""
    if a["verdict"] == b["verdict"]:
        return a
    evidence = a["evidence"] if a["verdict"] != "unsure" else b["evidence"]
    return {"verdict": "unsure", "evidence": evidence}


def load_prompt(variant: str, folder: Path | None = None) -> str:
    folder = folder or Path(__file__).resolve().parent
    return (folder / PROMPT_FILES[variant]).read_text(encoding="utf-8")


def judge(mode: str, prompt: str, decision: str, diff: str, model: str, url: str, timeout: float,
          call=call_model, line_call=call_line_model, numbered: tuple[str, dict] | None = None,
          reason_prompt: str | None = None) -> dict:
    """Checks one decision in the given mode. Used by run_check and by eval/run_eval.py.

    prompt is the system prompt for the mode (the line prompt in agree mode). reason_prompt is
    the line_reason prompt for agree mode (loaded from its file when None). Raises on model errors.
    """
    if mode == "legacy":
        return parse_verdict(call(prompt, decision, diff, model, url, timeout), diff)
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode}")
    text, lines = numbered or number_diff(diff)
    started = time.monotonic()

    def ask(system: str, reason: bool, left: float) -> dict:
        raw = line_call(system, decision, text, len(lines), model, url, left, reason)
        return parse_line_verdict(raw, lines, diff)

    if mode == "line":
        return ask(prompt, False, timeout)
    if mode == "line_reason":
        return ask(prompt, True, timeout)
    first = ask(prompt, False, timeout)
    left = timeout - (time.monotonic() - started)
    if left <= 0:
        raise TimeoutError("time budget")
    second = ask(reason_prompt if reason_prompt is not None else load_prompt("line_reason"), True, left)
    return _combine(first, second)


def run_check(spec: dict, diff: str, incomplete: bool, prompt: str, model: str, call=call_model,
              url: str = DEFAULT_OLLAMA, budget_seconds: float = 240, mode: str = "legacy",
              line_call=call_line_model, reason_prompt: str | None = None) -> list[dict]:
    """Checks each decision in order. mode defaults to legacy here so existing callers keep their
    behavior; main() passes the configured mode (default "line")."""
    started = time.monotonic()
    numbered = number_diff(diff) if mode != "legacy" else None
    results = []
    for d in spec.get("decisions", []):
        remaining = budget_seconds - (time.monotonic() - started)
        if remaining <= 0:
            results.append({"id": d["id"], "verdict": "unsure", "evidence": f"{ERROR_PREFIX} time budget"})
            continue
        try:
            result = judge(mode, prompt, d["text"], diff, model, url, remaining, call=call,
                           line_call=line_call, numbered=numbered, reason_prompt=reason_prompt)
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
    status = upload_status(report, url, token)
    return status is not None and 200 <= status < 300


def upload_status(report: dict, url: str, token: str) -> int | None:
    """Posts the report. Returns the HTTP status, or None when no answer came back."""
    try:
        req = urllib.request.Request(
            url, data=json.dumps(report).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-intent-token": token}, method="POST",
        )
        with _opener_for(url).open(req, timeout=UPLOAD_TIMEOUT) as res:
            return res.status
    except urllib.error.HTTPError as e:
        _log(f"upload failed with status {e.code}")
        return e.code
    except Exception as e:
        _log(f"upload failed: {type(e).__name__}")
    return None


def _version_tuple(text: str) -> tuple[int, ...] | None:
    m = re.match(r"^v?(\d+)\.(\d+)(?:\.(\d+))?", text.strip())
    return tuple(int(g or 0) for g in m.groups()) if m else None


def ollama_version_warning(url: str, timeout: float = 3) -> str | None:
    """Returns a warning when Ollama is older than 0.31.2, which can ignore the format schema.
    Returns None when the version is new enough or cannot be read."""
    try:
        endpoint = url.rstrip("/") + "/api/version"
        with _opener_for(endpoint).open(endpoint, timeout=timeout) as res:
            version = json.loads(res.read().decode("utf-8")).get("version")
    except Exception:
        return None
    parsed = _version_tuple(version) if isinstance(version, str) else None
    if parsed is None or parsed >= MIN_OLLAMA:
        return None
    return (f"Ollama {version} is older than 0.31.2 and may ignore the answer format "
            "(ollama/ollama#14645). Update Ollama for reliable checks.")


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
                     ("ollama", "INTENT_OLLAMA"), ("mode", "INTENT_MODE")):
        if os.environ.get(env):
            config[key] = os.environ[env]
    return {
        "url": config.get("url") or "",
        "token": config.get("token") or "",
        "model": config.get("model") or DEFAULT_MODEL,
        "ollama": config.get("ollama") or DEFAULT_OLLAMA,
        "mode": config.get("mode") if config.get("mode") in MODES else DEFAULT_MODE,
    }


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _append_jsonl(path: Path, row: dict) -> None:
    """Appends one line to a local history file. A failure here never affects the hook."""
    try:
        path.parent.mkdir(exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
    except OSError as e:
        _log(f"could not write {path.name}: {type(e).__name__}")


def _record_base(root: Path, session_id: str = "", lessons_injected: int = 0) -> int:
    out = _git(root, "rev-parse", "HEAD")
    if out.returncode != 0:
        return 0
    base = out.stdout.decode().strip()
    (root / ".intent").mkdir(exist_ok=True)
    (root / ".intent" / "base").write_text(base + "\n", encoding="utf-8")
    _append_jsonl(root / ".intent" / "sessions.jsonl",
                  {"v": 1, "ts": _now(), "sessionId": session_id, "base": base, "lessonsInjected": lessons_injected})
    return 0


def _monitor():
    """Imports monitor.py from this folder, or returns None when it is not installed."""
    try:
        import importlib.util
        path = Path(__file__).resolve().parent / "monitor.py"
        if not path.exists():
            return None
        spec = importlib.util.spec_from_file_location("intent_monitor", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception as e:
        _log(f"monitor unavailable: {type(e).__name__}")
        return None


def _session_start(root: Path) -> int:
    """SessionStart: give Claude this repository's recent lessons and warm the monitor model.

    Returns how many lessons were given."""
    monitor = _monitor()
    if monitor is None:
        return 0
    context = monitor.session_context(root)
    if context:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                             "additionalContext": context}}) + "\n")
    monitor.start_warm(root)
    return len(monitor.recent_lessons(monitor.read_lessons(root))) if context else 0


MAX_LESSONS_PER_UPLOAD = 10


def upload_lessons(root: Path, url: str, token: str, fallback_issue: str) -> None:
    """Sends monitor lessons not yet uploaded to the web trigger as proposed rules (ADDENDUM-2 4.5)."""
    monitor = _monitor()
    if monitor is None:
        return
    rows, count = monitor.pending_lessons(root)
    if not rows:
        return
    start = count - len(rows)  # line number of rows[0] in lessons.jsonl
    i = 0
    rejected = False  # a batch before this one was turned down and nothing has been accepted since
    while i < len(rows):
        # A batch is a run of consecutive lessons for one issue, so that after each upload
        # everything before it has been sent and lessons.sent can move forward.
        issue = rows[i].get("issueKey") or fallback_issue
        batch, j = [], i
        while j < len(rows) and len(batch) < MAX_LESSONS_PER_UPLOAD \
                and (rows[j].get("issueKey") or fallback_issue) == issue:
            r = rows[j]
            if r.get("lesson"):
                batch.append({"category": r.get("category", ""), "reason": redact(str(r.get("reason", ""))),
                              "lesson": redact(str(r["lesson"]))})
            j += 1
        if batch and isinstance(issue, str) and issue:
            status = upload_status({"kind": "lessons", "issueKey": issue, "lessons": batch}, url, token)
            if status in (400, 404):
                # Jira will not take these lessons (404: the issue has no spec), so they must not hold back
                # the ones after them. lessons.sent moves past them only when a later batch is accepted,
                # because a wrong web trigger URL can also answer 404.
                rejected = True
            elif status is None or not 200 <= status < 300:
                return  # the rest is tried again at the next Stop
            else:
                rejected = False
        if not rejected:
            monitor.mark_sent(root, start + j)
        i = j


MONITOR_OUTCOMES = ("allow", "deny", "unchecked", "skipped", "error", "disabled")
MAX_BLOCKED_UPLOAD = 50
_SECRET_PATTERNS = [
    re.compile(r"\bsk_(?:live|test)_[A-Za-z0-9]{8,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    re.compile(r"\b[A-Za-z0-9+/_-]{40,}={0,2}"),
]


def redact(text: str) -> str:
    """Removes secrets from a line of code or a model's reason, before anything leaves the machine."""
    for p in _SECRET_PATTERNS:
        text = p.sub("[redacted]", text)
    return text


def monitor_summary(root: Path, issue: str) -> dict | None:
    """The Build report body for one issue: counts and blocked calls, never code or commands."""
    rows = []
    try:
        with (root / ".intent" / "monitor.log.jsonl").open(encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get("issueKey") == issue:
                    rows.append(row)
    except OSError:
        return None
    if not rows:
        return None
    counts = {o: sum(1 for r in rows if r.get("outcome") == o) for o in MONITOR_OUTCOMES}
    times = sorted(r["seconds"] for r in rows if isinstance(r.get("seconds"), (int, float)))
    pick = lambda q: round(times[min(len(times) - 1, int(len(times) * q))], 2) if times else None  # noqa: E731
    blocked = [{
        "ts": r.get("ts", ""), "tool": r.get("tool", ""),
        "file": "" if r.get("tool") == "Bash" else r.get("file", ""),
        "outcome": r["outcome"], "category": r.get("category", ""), "cwe": r.get("cwe", ""),
        "reason": redact(r.get("reason", "")), "alternative": redact(r.get("alternative", "")),
        "failure": r.get("failure", ""),
    } for r in rows if r.get("outcome") in ("deny", "unchecked")][-MAX_BLOCKED_UPLOAD:]
    stamps = [r.get("ts", "") for r in rows if r.get("ts")]
    return {
        "kind": "monitor", "issueKey": issue,
        "summary": {
            "model": next((r["model"] for r in reversed(rows) if r.get("model")), ""),
            "counts": counts, "p50Seconds": pick(0.5), "p95Seconds": pick(0.95),
            "firstAt": min(stamps) if stamps else "", "lastAt": max(stamps) if stamps else "",
            "sessions": len({r.get("sessionId") for r in rows if r.get("sessionId")}),
        },
        "blocked": blocked,
    }


def _read_hook(stdin) -> dict | None:
    """Returns the hook input, or None when it cannot be read as a JSON object."""
    try:
        data = json.loads((stdin or sys.stdin).read())
    except (ValueError, OSError):
        return None
    return data if isinstance(data, dict) else None


def _run(argv: list[str], stdin) -> int:
    if "--record-base" in argv:
        root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
        source = stdin or sys.stdin
        hook = (_read_hook(source) if stdin is not None or not source.isatty() else None) or {}
        session = hook.get("session_id") if isinstance(hook.get("session_id"), str) else ""
        given = _session_start(root)
        _record_base(root, session, given)
        return 0

    hook = _read_hook(stdin)
    can_block = hook is not None and hook.get("stop_hook_active") is not True
    hook = hook or {}
    cwd = hook.get("cwd") if isinstance(hook.get("cwd"), str) else None
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd or os.getcwd())
    os.chdir(root)
    intent = root / ".intent"
    spec = _load_spec(intent / "spec.json")
    config = _load_config(root)
    if config["url"] and config["token"]:
        upload_lessons(root, config["url"], config["token"], spec["issueKey"] if spec else "")
    if spec is None:
        return 0
    if config["url"] and config["token"]:
        summary = monitor_summary(root, spec["issueKey"])
        if summary:
            upload(summary, config["url"], config["token"])

    base = None
    try:
        base = (intent / "base").read_text(encoding="utf-8").strip() or None
    except OSError:
        pass
    diff, incomplete = collect_diff(root, base)
    if not diff.strip():
        return 0

    mode = config["mode"]
    try:
        prompt = load_prompt("legacy" if mode == "legacy" else "line_reason" if mode == "line_reason" else "line")
        reason_prompt = load_prompt("line_reason") if mode == "agree" else None
    except OSError as e:
        _log(f"missing prompt file: {e}")
        return 0

    digest = hashlib.sha256(json.dumps(
        {"decisions": spec["decisions"], "diff": diff, "prompt": prompt, "reason_prompt": reason_prompt,
         "model": config["model"], "mode": mode},
        sort_keys=True,
    ).encode("utf-8")).hexdigest()
    try:
        if (intent / "last").read_text(encoding="utf-8").strip() == digest:
            return 0
    except OSError:
        pass

    started = time.monotonic()
    results = run_check(spec, diff, incomplete, prompt, config["model"], url=config["ollama"], mode=mode,
                        reason_prompt=reason_prompt)
    seconds = round(time.monotonic() - started, 3)
    warning = ollama_version_warning(config["ollama"])
    if warning:
        _log(warning)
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

    # Evidence is a line of the developer's code, so it can hold the very secret a decision forbids.
    # result.json and the message to Claude stay on this machine and show the line as it is.
    outgoing = {**report, "results": [{**r, "evidence": redact(r["evidence"])} for r in results]}
    uploaded = upload(outgoing, config["url"], config["token"]) if config["url"] and config["token"] else None

    reason = block_reason(spec, results)
    blocked = bool(reason and can_block)
    if blocked:
        sys.stdout.write(json.dumps({"decision": "block", "reason": reason}) + "\n")
    _append_jsonl(intent / "checks.jsonl", {
        "v": 1, "ts": _now(), "issueKey": spec["issueKey"], "specCreatedAt": spec["createdAt"],
        "model": config["model"], "mode": mode, "seconds": seconds, "base": base, "incomplete": incomplete,
        **diff_stats(diff), "results": results, "blocked": blocked, "uploaded": uploaded,
    })
    return 0


def diff_stats(diff: str) -> dict:
    """Files, added and removed lines in collect_diff output, for checks.jsonl.

    Tracked files are git unified diffs ("--- a/x", "+++ b/x", hunks). Untracked files are
    "+++ <path>" followed by the whole file, with no "--- " line and no "+" prefixes.
    """
    files, added, removed = set(), 0, 0
    raw = False  # inside an untracked file's content
    previous = ""
    for line in _diff_lines(diff):
        if line.startswith("diff --git") and not raw:
            pass  # a file header; its "+++ " line names the file
        elif line.startswith("+++ ") and not previous.startswith("--- "):
            files.add(line[4:].strip())
            raw = True
        elif line.startswith("+++ "):
            name = line[4:].strip()
            if name != "/dev/null":
                files.add(name[2:] if name.startswith("b/") else name)
            raw = False
        elif raw:
            added += 1
        elif line.startswith("--- "):
            pass
        elif line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
        previous = line
    return {"diffFiles": len(files), "diffAdded": added, "diffRemoved": removed}


def main(argv: list[str] | None = None, stdin=None) -> int:
    try:
        return _run(sys.argv[1:] if argv is None else list(argv), stdin)
    except Exception as e:  # never break a Claude Code session
        _log(f"{type(e).__name__}: {e}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
