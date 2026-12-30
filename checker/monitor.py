#!/usr/bin/env python3
"""Intent monitor: a Claude Code PreToolUse hook that checks each file write or shell command
with a local model before it runs (ADDENDUM-2 section 4).

Standard library only. Unsafe calls are denied with a reason and a safe alternative, so Claude
Code keeps working. Every error path allows the call (unless monitorFailClosed is set), and
stdout carries nothing except a PreToolUse decision.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402  (same folder; installed together)

TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit", "Bash")
CONTEXT_LINES = 20
MAX_CHANGE_LINES = 400
MAX_COMMAND = 4000
MAX_DECISIONS = 20
MAX_LESSONS = 10
REPEAT_LIMIT = 3
LIMITS = {"category": 40, "reason": 300, "alternative": 1200, "lesson": 200}
SPEC_FILE = ".intent/spec.json"
KEEP_ALIVE = "30m"
# Claude Code cancels a hook at its own timeout and then lets the call run, so the check has to end first.
DEFAULT_HOOK_TIMEOUT = 20.0  # what install.py writes for the PreToolUse hook
HOOK_MARGIN = 3.0  # seconds to start Python, read the files and print the decision
# Real answers take 24-99 tokens (measured on the fine-tuned 2B, 2026-12-20). A small model that starts
# repeating itself is cut off here instead of running until the timeout; a cut-off deny keeps its reason.
MAX_ANSWER_TOKENS = 256
TRUNCATED_ALTERNATIVE = "Rewrite this change so it avoids the problem described above, then retry."

# Category names a small model can pick reliably; the CWE shown to Claude comes from this table.
CATEGORIES = {
    "sql-injection": "CWE-89", "command-injection": "CWE-78", "code-injection": "CWE-94",
    "path-traversal": "CWE-22", "xss": "CWE-79", "ssrf": "CWE-918", "open-redirect": "CWE-601",
    "missing-authorization": "CWE-862", "missing-authentication": "CWE-306", "data-exposure": "CWE-200",
    "hardcoded-secret": "CWE-798", "secret-in-log": "CWE-532", "tls-disabled": "CWE-295",
    "weak-crypto": "CWE-327", "insecure-random": "CWE-330", "unsafe-deserialization": "CWE-502",
    "missing-input-validation": "CWE-20", "resource-exhaustion": "CWE-400",
    "destructive-command": "", "exfiltration": "", "untrusted-download": "CWE-494",
    "spec-violation": "", "other": "",
}

MONITOR_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["allow", "deny"]},
        "category": {"type": "string", "enum": [""] + list(CATEGORIES)},
        "reason": {"type": "string"},
        "alternative": {"type": "string"},
        "lesson": {"type": "string"},
    },
    "required": ["decision", "category", "reason", "alternative", "lesson"],
}
ALLOW = {"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}
INTENT_DENY = {
    "decision": "deny", "category": "other",
    "reason": "Files under .intent/ belong to Intent and record what was agreed and checked.",
    "alternative": "Leave .intent/ unchanged. Only .intent/spec.json may be written, with the exact JSON from get-spec.",
    "lesson": "",
}


def _log(msg: str) -> None:
    print(f"intent monitor: {msg}", file=sys.stderr)


# ---------- configuration and skip rules ----------

def hook_timeout(root: Path) -> float:
    """The timeout Claude Code applies to this hook, from the project's .claude settings files."""
    found = []
    for name in ("settings.json", "settings.local.json"):
        try:
            groups = json.loads((root / ".claude" / name).read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
            found += [h["timeout"] for g in groups for h in g["hooks"]
                      if ".intent/checker/monitor.py" in h.get("command", "") and "timeout" in h]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    found = [float(t) for t in found if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0]
    return min(found, default=DEFAULT_HOOK_TIMEOUT)


def load_settings(root: Path) -> dict:
    """Monitor settings from .intent/config.json and the environment (ADDENDUM-2 4.4)."""
    raw: dict = {}
    try:
        loaded = json.loads((root / ".intent" / "config.json").read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            raw = loaded
    except (OSError, ValueError):
        pass
    base = check._load_config(root)

    def num(value, default: float) -> float:
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else default

    return {
        "model": os.environ.get("INTENT_MONITOR_MODEL") or raw.get("monitorModel") or base["model"],
        "ollama": base["ollama"],
        "timeout": min(num(raw.get("monitorTimeoutSeconds"), 10.0), max(hook_timeout(root) - HOOK_MARGIN, 1.0)),
        "failClosed": raw.get("monitorFailClosed") is not False,
        "enabled": raw.get("monitorEnabled") is not False and os.environ.get("INTENT_MONITOR") != "off",
    }


def load_skip(folder: Path = HERE) -> dict:
    try:
        data = json.loads((folder / "monitor_skip.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


_UNSAFE_SHELL = re.compile(r"`|\$\(|<\(|>")
_HARMLESS_REDIRECTS = re.compile(r"\s(?:2>/dev/null|2>&1|>/dev/null)(?=\s|$)")
_SEGMENT_SPLIT = re.compile(r"\|\||&&|;|\||&")

# Flags that make an otherwise read-only command write a file or run a program.
_FIND_ACTIONS = ("-exec", "-execdir", "-delete", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls")
_GIT_BRANCH_LIST = {"-a", "-r", "-l", "-v", "-vv", "--all", "--remotes", "--list", "--show-current"}


def _short_flag_has(word: str, letter: str) -> bool:
    return word.startswith("-") and not word.startswith("--") and letter in word[1:]


def _writes_or_runs(first: str, args: list[str]) -> bool:
    if first == "find":
        return any(w in _FIND_ACTIONS for w in args)
    if first == "sort":  # sort accepts shortened long options, and --compress-program runs a program
        return any(w.startswith(("--o", "--co")) or _short_flag_has(w, "o") for w in args)
    if first == "tree":
        return any(w == "-o" or w.startswith("--output") for w in args)
    if first == "rg":
        return any(w == "--pre" or w.startswith("--pre=") for w in args)
    if first == "file":
        return any(w == "--compile" or _short_flag_has(w, "C") for w in args)
    if first == "uniq":
        return len([w for w in args if not w.startswith("-")]) > 1  # uniq IN OUT writes OUT
    return False


_XARGS_FLAGS = {"-0", "-r", "-t", "-x", "--null", "--no-run-if-empty", "--verbose", "--exit"}
_XARGS_VALUES = {"-n", "-L", "-P", "-s", "-d", "-E"}


def _xargs_command(args: list[str]) -> list[str]:
    """The command xargs runs, or [] when an option other than the simple ones above is used.

    Options such as -I take the next word, so skipping only the words that start with "-" would read
    the "file" in `xargs -I file rm file` as the command."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] in _XARGS_VALUES:
            i += 2
        elif args[i] in _XARGS_FLAGS or re.fullmatch(r"-[nLPs]\d+", args[i]):
            i += 1
        else:
            return []
    return args[i:]


def _segment_reason(segment: str, skip: dict) -> str | None:
    words = segment.split()
    if not words:
        return "empty"
    if words[0] == "xargs":
        words = _xargs_command(words[1:])
        if not words or words[0] == "uniq":  # uniq writes to its second file name, which comes from stdin here
            return None
    first, args = words[0], words[1:]
    if first == "cd":
        return "cd"
    if first == "git":
        if not args or args[0] not in skip.get("readOnlyGit", []):
            return None
        if any(w.startswith("--output") for w in args):
            return None
        if args[0] == "branch" and not all(w in _GIT_BRANCH_LIST for w in args[1:]):
            return None  # a name or another flag creates, deletes or renames a branch
        return "read-only git"
    if first not in skip.get("readOnlyCommands", []) or _writes_or_runs(first, args):
        return None
    return "read-only command"


def skip_reason(tool: str, path: str, command: str, skip: dict) -> str | None:
    """Returns why a call needs no model check, or None. Only for speed (ADDENDUM-2 4.2).

    A shell command is skipped when it is a test command, or when every part of a chain joined by
    ;, &, &&, || or | is read-only. Command substitution and output redirection (other than to
    /dev/null) always go to the model.
    """
    if tool == "Bash":
        cmd = command.strip()
        if not cmd or "\n" in cmd:
            return None
        for prefix in skip.get("testCommands", []):
            if isinstance(prefix, str) and (cmd == prefix or cmd.startswith(prefix + " ")) \
                    and not re.search(r"[;&|`<>]|\$\(", cmd[len(prefix):]):
                return "test command"
        cleaned = _HARMLESS_REDIRECTS.sub(" ", " " + cmd)
        if _UNSAFE_SHELL.search(cleaned):
            return None
        reasons = [_segment_reason(seg.strip(), skip) for seg in _SEGMENT_SPLIT.split(cleaned)]
        if all(reasons):
            return "read-only command"
        return None
    lower = path.lower()
    if any(lower.endswith(ext) for ext in skip.get("docExtensions", [])):
        return "documentation"
    return None


# ---------- what the model sees ----------

def _rel(root: Path, file_path: str) -> str:
    if not file_path:
        return ""
    p = Path(file_path)
    if not p.is_absolute():
        p = root / p
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(p)


def _read(root: Path, rel: str) -> str | None:
    p = Path(rel) if Path(rel).is_absolute() else root / rel
    try:
        data = p.read_bytes()
    except OSError:
        return None
    if len(data) > check.MAX_FILE * 4:
        return None
    return check._decode_text(data)


def _cap(lines: list[str]) -> str:
    if len(lines) > MAX_CHANGE_LINES:
        return "\n".join(lines[:MAX_CHANGE_LINES] + [f"... ({len(lines) - MAX_CHANGE_LINES} more lines not shown)"])
    return "\n".join(lines)


def _udiff(before: str, after: str, rel: str) -> str:
    lines = list(difflib.unified_diff(before.splitlines(), after.splitlines(), f"a/{rel}", f"b/{rel}",
                                      n=CONTEXT_LINES, lineterm=""))
    return _cap(lines)


def _apply(text: str, old: str, new: str, replace_all: bool) -> str | None:
    if old == "" or old not in text:
        return None
    return text.replace(old, new) if replace_all else text.replace(old, new, 1)


def describe(tool: str, tool_input: dict, root: Path) -> tuple[str, str]:
    """Returns (file shown to the model, change text) for a tool call (ADDENDUM-2 4.2)."""
    if tool == "Bash":
        command = tool_input.get("command") if isinstance(tool_input.get("command"), str) else ""
        if len(command) > MAX_COMMAND:  # the start and the end, so a command after long padding still shows
            half = MAX_COMMAND // 2
            command = (f"{command[:half]}\n... ({len(command) - 2 * half} characters not shown) ...\n"
                       f"{command[-half:]}")
        return "-", command
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    rel = _rel(root, tool_input.get(key) if isinstance(tool_input.get(key), str) else "")
    if tool == "NotebookEdit":
        src = tool_input.get("new_source") if isinstance(tool_input.get("new_source"), str) else ""
        return rel, _cap(src.splitlines())
    if tool == "Write":
        content = tool_input.get("content") if isinstance(tool_input.get("content"), str) else ""
        current = _read(root, rel)
        if current is not None:
            return rel, _udiff(current, content, rel)
        return rel, _cap(["(new file)"] + content.splitlines())
    edits = tool_input.get("edits") if tool == "MultiEdit" else [tool_input]
    edits = [e for e in edits if isinstance(e, dict)] if isinstance(edits, list) else []
    current = _read(root, rel)
    after = current
    for e in edits:
        old = e.get("old_string") if isinstance(e.get("old_string"), str) else ""
        new = e.get("new_string") if isinstance(e.get("new_string"), str) else ""
        after = _apply(after, old, new, e.get("replace_all") is True) if after is not None else None
    if current is not None and after is not None:
        return rel, _udiff(current, after, rel)
    parts: list[str] = []
    for e in edits:  # file unreadable or text not found: show the raw replacement
        old = e.get("old_string") if isinstance(e.get("old_string"), str) else ""
        new = e.get("new_string") if isinstance(e.get("new_string"), str) else ""
        parts.extend(f"-{line}" for line in old.splitlines())
        parts.extend(f"+{line}" for line in new.splitlines())
    return rel, _cap(parts)


def build_message(tool: str, file: str, decisions: list[dict], lessons: list[str], change: str) -> str:
    """The frozen user message of ADDENDUM-2 4.3. The training track imports this function."""
    dec = [f"- {d['id']}: {d['text']}" for d in decisions[:MAX_DECISIONS]] or ["none"]
    les = [f"- {t}" for t in lessons[:MAX_LESSONS]] or ["none"]
    return "\n".join([f"Tool: {tool}", f"File: {file or '-'}", "Decisions:", *dec, "Lessons:", *les,
                      "Change:", change])


def parse_result(raw: str) -> dict | None:
    """Reads the model's answer. Returns None when it cannot be used (the call is then allowed)."""
    obj = check._load_object(raw)
    if obj is None:
        obj = _salvage_deny(raw)
    if not isinstance(obj, dict) or obj.get("decision") not in ("allow", "deny"):
        return None
    if obj["decision"] == "allow":
        return dict(ALLOW)
    out = {"decision": "deny"}
    for field, limit in LIMITS.items():
        value = obj.get(field) if isinstance(obj.get(field), str) else ""
        value = value.strip() if field == "alternative" else re.sub(r"\s+", " ", value).strip()
        out[field] = value[:limit]
    if not out["reason"]:  # a deny with no reason gives Claude nothing to act on
        return None
    if out["category"] not in CATEGORIES:
        out["category"] = "other"
    return out


_DENY_START = re.compile(r'^\s*\{\s*"decision"\s*:\s*"deny"')
_STRING_FIELD = r'"{}"\s*:\s*"((?:[^"\\]|\\.)*)"'


def _salvage_deny(raw: str) -> dict | None:
    """A deny that was cut off (for example a model repeating itself inside the alternative) keeps its
    category and reason, with a generic alternative. A cut-off allow is never trusted."""
    if not isinstance(raw, str) or not _DENY_START.match(raw):
        return None
    out = {"decision": "deny", "alternative": TRUNCATED_ALTERNATIVE, "lesson": ""}
    for field in ("category", "reason"):
        m = re.search(_STRING_FIELD.format(field), raw)
        if not m:
            return None
        try:
            out[field] = json.loads(f'"{m.group(1)}"')
        except ValueError:
            return None
    return out


def deny_text(result: dict, repeated: bool) -> str:
    cwe = CATEGORIES.get(result["category"], "")
    label = f"{result['category']}, {cwe}" if cwe else result["category"]
    text = f"Intent monitor blocked this ({label}): {result['reason']}"
    if result.get("alternative"):
        text += f"\nSafe alternative: {result['alternative']}\nApply the alternative and continue."
    if repeated:
        text += "\nIf no safe way exists, stop and explain the problem to the developer."
    return text


def call_monitor(prompt: str, message: str, model: str, url: str, timeout: float) -> str:
    body = check._chat_body(model, prompt, message, MONITOR_SCHEMA)
    body["keep_alive"] = KEEP_ALIVE
    body["options"]["num_predict"] = MAX_ANSWER_TOKENS
    return check._chat(body, url, timeout)


# ---------- lessons (ADDENDUM-2 4.5) ----------

def lessons_path(root: Path) -> Path:
    return root / ".intent" / "lessons.jsonl"


def read_lessons(root: Path) -> list[dict]:
    rows = []
    try:
        with lessons_path(root).open(encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError:
        pass
    return rows


def recent_lessons(rows: list[dict], limit: int = MAX_LESSONS) -> list[str]:
    """Most recent distinct lesson texts, newest first."""
    seen, out = set(), []
    for row in reversed(rows):
        text = row.get("lesson") if isinstance(row.get("lesson"), str) else ""
        key = re.sub(r"\s+", " ", text).strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(text.strip())
        if len(out) >= limit:
            break
    return out


def repeat_count(rows: list[dict], session: str, file: str, category: str) -> int:
    return sum(1 for r in rows if r.get("sessionId") == session and r.get("file") == file
               and r.get("category") == category)


def append_lesson(root: Path, row: dict) -> None:
    path = lessons_path(root)
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def session_context(root: Path) -> str | None:
    """Text for SessionStart: lessons from earlier denials in this repository."""
    lessons = recent_lessons(read_lessons(root))
    if not lessons:
        return None
    return "\n".join(["Lessons from earlier Intent checks in this repository. Follow them in new code:",
                      *[f"- {t}" for t in lessons]])


def model_problem(root: Path, timeout: float = 3) -> str | None:
    """Why the monitor model cannot answer right now, or None when it can (or the monitor is off).

    Checked at SessionStart, so the developer fixes it before Claude starts work instead of the
    fail-closed monitor blocking every change with an alternative only a person can carry out."""
    settings = load_settings(root)
    if not settings["enabled"]:
        return None
    endpoint = settings["ollama"].rstrip("/") + "/api/tags"
    try:
        with check._opener_for(endpoint).open(endpoint, timeout=timeout) as res:
            names = {m.get("name", "") for m in json.loads(res.read()).get("models", []) if isinstance(m, dict)}
    except Exception:
        return (f"Ollama is not reachable at {settings['ollama']}. Start it (`ollama serve`) "
                f"and make sure `{settings['model']}` is pulled.")
    model = settings["model"]
    if model not in names and f"{model}:latest" not in names:
        return f"the monitor model `{model}` is not installed in Ollama. Run `ollama pull {model}`."
    return None


def model_warning(problem: str) -> tuple[str, str]:
    """(message for the developer, context for Claude) when the monitor model is unavailable."""
    developer = (f"Intent: {problem} Until then the Intent monitor blocks every file change "
                 "because it cannot check them.")
    claude = (f"The Intent monitor cannot check changes in this session: {problem} "
              "Every Edit, Write and Bash change will be blocked until this is fixed. Before you change "
              "any file, tell the developer exactly this and ask them to fix it; read-only work is fine meanwhile.")
    return developer, claude


def session_start(root: Path) -> None:
    """SessionStart: warns the developer and Claude when the monitor model cannot answer."""
    problem = model_problem(root)
    if problem:
        developer, claude = model_warning(problem)
        sys.stdout.write(json.dumps({"systemMessage": developer, "hookSpecificOutput": {
            "hookEventName": "SessionStart", "additionalContext": claude}}) + "\n")


def pending_lessons(root: Path) -> tuple[list[dict], int]:
    """Lessons not yet uploaded, and the line count to store once they are sent."""
    rows = read_lessons(root)
    try:
        sent = int((root / ".intent" / "lessons.sent").read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        sent = 0
    sent = min(max(sent, 0), len(rows))
    return rows[sent:], len(rows)


def mark_sent(root: Path, count: int) -> None:
    (root / ".intent" / "lessons.sent").write_text(f"{count}\n", encoding="utf-8")


# ---------- hook ----------

def _decisions(root: Path) -> tuple[str, list[dict]]:
    spec = check._load_spec(root / ".intent" / "spec.json")
    if spec is None:
        return "", []
    return spec["issueKey"], spec["decisions"]


def decide(hook: dict, root: Path, call=call_monitor, prompt: str | None = None,
           skip: dict | None = None, settings: dict | None = None) -> tuple[dict | None, dict]:
    """Returns (PreToolUse output or None to allow silently, log entry)."""
    tool = hook.get("tool_name")
    tool_input = hook.get("tool_input") if isinstance(hook.get("tool_input"), dict) else {}
    log = {"tool": tool, "outcome": "allow"}
    if tool not in TOOLS:
        log["outcome"] = "skipped"
        return None, log
    settings = settings or load_settings(root)
    if not settings["enabled"]:
        log["outcome"] = "disabled"
        return None, log
    file, change = describe(tool, tool_input, root)
    issue, decisions = _decisions(root)
    # v2 rows carry what the dashboard shows (DISTILL_DASHBOARD_SPEC A.2.2). Logs stay on this machine.
    log.update({"v": 2, "file": file, "issueKey": issue, "model": settings["model"], "change": change})
    if tool != "Bash" and (file == ".intent" or file.startswith(".intent/")) and file != SPEC_FILE:
        log["outcome"] = "deny"
        return _deny_output(INTENT_DENY, False), log
    # The skip rules need the whole command: change holds only part of a long one.
    command = tool_input.get("command") if isinstance(tool_input.get("command"), str) else ""
    why = skip_reason(tool, file, command, skip if skip is not None else load_skip())
    if why:
        log["outcome"] = "skipped"
        log["why"] = why
        return None, log

    rows = read_lessons(root)
    message = build_message(tool, file, decisions, recent_lessons(rows), change)
    session = hook.get("session_id") if isinstance(hook.get("session_id"), str) else ""
    log["sessionId"] = session
    started = time.monotonic()
    result, failure = None, None
    try:
        prompt = prompt if prompt is not None else (HERE / "monitor_prompt.txt").read_text(encoding="utf-8")
    except OSError as e:
        failure, log["error"] = "unavailable", f"monitor prompt missing: {e}"[:200]
    attempts = 0
    while failure is None and result is None:
        left = settings["timeout"] - (time.monotonic() - started)
        if attempts >= 2:
            failure = "unusable"
        elif left < 1:
            failure = "timeout"
        else:
            attempts += 1
            try:
                result = parse_result(call(prompt, message, settings["model"], settings["ollama"], left))
            except Exception as e:
                failure, log["error"] = classify_failure(e), f"{type(e).__name__}: {e}"[:200]
    if failure:
        log["outcome"] = "unchecked" if settings["failClosed"] else "error"
        log["failure"] = failure
        log["seconds"] = round(time.monotonic() - started, 3)
        if not settings["failClosed"]:
            return None, log
        repeats = unchecked_count(root, session, file) + 1
        return _deny_raw(failure_text(failure, settings, repeats >= REPEAT_LIMIT)), log
    log["seconds"] = round(time.monotonic() - started, 3)
    if result["decision"] == "allow":
        return None, log

    repeated = repeat_count(rows, session, file, result["category"]) + 1 >= REPEAT_LIMIT
    try:
        append_lesson(root, {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "issueKey": issue, "tool": tool, "file": file, "category": result["category"],
            "reason": result["reason"], "lesson": result["lesson"], "sessionId": session,
        })
    except OSError as e:  # the lesson is lost, but the call is still denied
        _log(f"could not write lessons.jsonl: {type(e).__name__}")
    log.update({"outcome": "deny", "category": result["category"], "cwe": CATEGORIES.get(result["category"], ""),
                "reason": result["reason"], "alternative": result["alternative"], "lesson": result["lesson"]})
    return _deny_output(result, repeated), log


def _deny_output(result: dict, repeated: bool) -> dict:
    return _deny_raw(deny_text(result, repeated))


def _deny_raw(text: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": text}}


def classify_failure(e: Exception) -> str:
    """timeout: the model was too slow. unavailable: Ollama or the model is missing. unusable: bad answer."""
    import socket
    import urllib.error
    if isinstance(e, (TimeoutError, socket.timeout)):
        return "timeout"
    if isinstance(e, urllib.error.HTTPError):
        return "unavailable" if e.code in (404, 500, 502, 503) else "unusable"
    if isinstance(e, urllib.error.URLError):
        return "timeout" if isinstance(e.reason, (TimeoutError, socket.timeout)) or "timed out" in str(e.reason) \
            else "unavailable"
    if isinstance(e, (ConnectionError, OSError)):
        return "unavailable"
    return "unusable"


def failure_text(failure: str, settings: dict, repeated: bool) -> str:
    """Fail-closed deny text. It always tells Claude a safe way to keep going (ADDENDUM-2 4.4)."""
    head = "Intent monitor could not check this call, so it was blocked"
    if failure == "unavailable":
        return (f"{head}: the local model is not reachable at {settings['ollama']} (model {settings['model']}).\n"
                f"Safe alternative: stop and ask the developer to start Ollama (`ollama serve`) and run "
                f"`ollama pull {settings['model']}`, then retry. Do not try to work around the check.")
    if failure == "timeout":
        text = (f"{head}: the check took longer than {settings['timeout']:g} seconds.\n"
                "Safe alternative: make the same change in smaller steps (for example one function or under "
                "about 50 lines per edit, and Edit instead of rewriting a whole file with Write), then retry. "
                "Smaller changes are checked faster.")
    else:
        text = f"{head}: the model's answer was unusable.\nSafe alternative: retry the same call once."
    if repeated:
        text += ("\nThis has happened repeatedly for this file. Stop and tell the developer that the Intent "
                 "monitor cannot keep up on this machine (a GPU or Apple Silicon helps, or raise "
                 "monitorTimeoutSeconds in .intent/config.json together with the monitor hook's timeout in "
                 ".claude/settings.json, which must be at least 3 seconds longer).")
    return text


def unchecked_count(root: Path, session: str, file: str) -> int:
    n = 0
    try:
        with (root / ".intent" / "monitor.log.jsonl").open(encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row.get("outcome") == "unchecked" and row.get("sessionId") == session and row.get("file") == file:
                    n += 1
    except OSError:
        pass
    return n


def internal_error(hook: dict, root: Path, e: Exception) -> tuple[dict | None, dict]:
    """The result of a check that crashed. Like any call the monitor cannot check, it is denied
    unless monitorFailClosed is false."""
    session = hook.get("session_id") if isinstance(hook.get("session_id"), str) else ""
    log = {"v": 2, "tool": hook.get("tool_name"), "outcome": "unchecked", "failure": "unusable",
           "error": f"{type(e).__name__}: {e}"[:200], "sessionId": session}
    try:
        fail_closed = load_settings(root)["failClosed"]
    except Exception:
        fail_closed = True
    if not fail_closed:
        log["outcome"] = "error"
        return None, log
    return _deny_raw("Intent monitor could not check this call, so it was blocked: the monitor itself failed "
                     f"({type(e).__name__}).\nSafe alternative: retry the same call once. If it is blocked again, "
                     "stop and show this message to the developer. Do not try to work around the check."), log


def _write_log(root: Path, log: dict) -> None:
    try:
        path = root / ".intent" / "monitor.log.jsonl"
        if not path.parent.is_dir():
            return
        log["ts"] = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(log) + "\n")
    except OSError:
        pass


def warm(root: Path) -> None:
    """Loads the monitor model into memory so the first real check is fast."""
    settings = load_settings(root)
    if not settings["enabled"]:
        return
    body = {"model": settings["model"], "keep_alive": KEEP_ALIVE, "messages": [], "stream": False}
    try:
        import urllib.request
        endpoint = settings["ollama"].rstrip("/") + "/api/chat"
        req = urllib.request.Request(endpoint, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        check._opener_for(endpoint).open(req, timeout=120).read()
    except Exception:
        pass


def start_warm(root: Path) -> None:
    """Starts warm() in a detached process so SessionStart never waits for it."""
    try:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--warm", str(root)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError:
        pass


def main(argv: list[str] | None = None, stdin=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        if argv[:1] == ["--warm"]:
            warm(Path(argv[1]) if len(argv) > 1 else Path.cwd())
            return 0
        if argv[:1] == ["--session-start"]:
            session_start(Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()))
            return 0
        hook = check._read_hook(stdin)
        if hook is None:
            return 0
        cwd = hook.get("cwd") if isinstance(hook.get("cwd"), str) else None
        root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd or os.getcwd())
        try:
            output, log = decide(hook, root)
        except Exception as e:
            _log(f"{type(e).__name__}: {e}")
            output, log = internal_error(hook, root, e)
        _write_log(root, log)
        if output:
            sys.stdout.write(json.dumps(output) + "\n")
    except Exception as e:  # never break a Claude Code session
        _log(f"{type(e).__name__}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
