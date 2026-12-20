"""Dashboard metrics (DISTILL_DASHBOARD_SPEC A.5). Pure functions, standard library only."""
from __future__ import annotations

import math
import re

STOPPED = ("deny", "unchecked")
VERDICTS = ("followed", "violated", "unsure")
FILE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# monitor.describe: Bash rows carry file "-"; file tools the repository-relative path.
OUTCOMES = ("allow", "skipped", "deny", "unchecked", "error", "disabled")
_ANSWER_ID = re.compile(r"^a\d+$")
_DEFAULT_MARK = " (default, not confirmed)"
_PUNCT_ONLY = re.compile(r"^[\W_]*$")
_CAP_MARK = re.compile(r"^\.\.\. \(\d+ more lines not shown\)$")


# ---------------------------------------------------------------- lines and diffs

def normalize(line: str) -> str:
    """Trim and collapse whitespace (A.5.3 step 2)."""
    return " ".join(line.split())


def significant(line: str) -> bool:
    """Lines shorter than 8 characters, or only punctuation or brackets, are ignored."""
    return len(line) >= 8 and not _PUNCT_ONLY.match(line)


def change_added_lines(change: str, tool: str) -> list[str]:
    """Normalized, significant lines a monitored change would add.

    File tools: lines starting with "+" (not "+++") in the unified diff. Bash: the whole command.
    """
    if not isinstance(change, str) or not change:
        return []
    lines = change.splitlines()
    if lines and _CAP_MARK.match(lines[-1]):
        lines = lines[:-1]
    if tool == "Bash" or tool == "NotebookEdit":
        raw = lines  # the whole command, or the cell's new source
    elif lines and lines[0] == "(new file)":
        raw = lines[1:]  # monitor.describe shows a new file as "(new file)" and its raw content
    else:
        raw = [l[1:] for l in lines if l.startswith("+") and not l.startswith("+++")]
    out = []
    for line in raw:
        n = normalize(line)
        if significant(n):
            out.append(n)
    return out


def split_diff(diff: str) -> list[dict]:
    """Splits collect_diff output into files.

    Tracked files are git unified diffs. Untracked files are "+++ <path>" followed by the whole
    file, with no "--- " line before it and no "+" prefixes (the rule of check.py diff_stats).
    Each file is {path, status: "modified"|"new"|"deleted"|"untracked", added, removed,
    lines: [{t: "+"|"-"|" "|"@", text}]}.
    """
    files: list[dict] = []
    cur: dict | None = None
    raw = False
    previous = ""
    for line in diff.splitlines():
        if line.startswith("diff --git"):
            raw = False
            m = re.match(r"diff --git a/(.*) b/(.*)$", line)
            cur = {"path": m.group(2) if m else line[11:], "status": "modified", "added": 0, "removed": 0,
                   "lines": []}
            files.append(cur)
        elif line.startswith("+++ ") and not previous.startswith("--- "):
            raw = True
            cur = {"path": line[4:].strip(), "status": "untracked", "added": 0, "removed": 0, "lines": []}
            files.append(cur)
        elif cur is None:
            pass
        elif raw:
            cur["added"] += 1
            cur["lines"].append({"t": "+", "text": line})
        elif line.startswith("+++ "):
            name = line[4:].strip()
            if name != "/dev/null":
                cur["path"] = name[2:] if name.startswith("b/") else name
        elif line.startswith("--- "):
            if line[4:].strip() == "/dev/null":
                cur["status"] = "new"
        elif line.startswith("deleted file"):
            cur["status"] = "deleted"
        elif line.startswith("new file"):
            cur["status"] = "new"
        elif line.startswith("@@"):
            cur["lines"].append({"t": "@", "text": line})
        elif line.startswith("+"):
            cur["added"] += 1
            cur["lines"].append({"t": "+", "text": line[1:]})
        elif line.startswith("-"):
            cur["removed"] += 1
            cur["lines"].append({"t": "-", "text": line[1:]})
        elif line.startswith(" "):
            cur["lines"].append({"t": " ", "text": line[1:]})
        elif line.startswith("\\") or line.startswith("index ") or line.startswith("similarity") \
                or line.startswith("old mode") or line.startswith("new mode"):
            pass
        elif cur["lines"]:
            cur["lines"].append({"t": " ", "text": line})
        previous = line
    return files


def final_added_set(files: list[dict]) -> set[str]:
    """Normalized added lines of the final diff."""
    out = set()
    for f in files:
        for l in f["lines"]:
            if l["t"] == "+":
                n = normalize(l["text"])
                if n:
                    out.add(n)
    return out


# ---------------------------------------------------------------- A.5.1 monitor counts

def percentile(values: list[float], p: float) -> float | None:
    """Nearest-rank percentile, or None when there are no values."""
    vals = sorted(v for v in values if isinstance(v, (int, float)))
    if not vals:
        return None
    k = max(0, min(len(vals) - 1, math.ceil(p / 100 * len(vals)) - 1))
    return round(float(vals[k]), 3)


def monitor_stats(rows: list[dict]) -> dict:
    counts = {o: 0 for o in OUTCOMES}
    for r in rows:
        o = r.get("outcome")
        counts[o] = counts.get(o, 0) + 1
    seconds = [r["seconds"] for r in rows if isinstance(r.get("seconds"), (int, float))]
    slowest = sorted((r for r in rows if isinstance(r.get("seconds"), (int, float))),
                     key=lambda r: r["seconds"], reverse=True)[:5]
    failures: dict[str, int] = {}  # "<outcome>:<failure>" -> count; unchecked was blocked, error let through
    for r in rows:
        if r.get("outcome") in ("unchecked", "error") and r.get("failure"):
            k = f"{r['outcome']}:{r['failure']}"
            failures[k] = failures.get(k, 0) + 1
    return {
        "counts": counts,
        "total": len(rows),
        "checked": counts["allow"] + counts["deny"],
        "stopped": counts["deny"] + counts["unchecked"],
        "wentThrough": counts["allow"],
        "quickPassed": counts["skipped"],
        "p50": percentile(seconds, 50),
        "p95": percentile(seconds, 95),
        "totalSeconds": round(sum(seconds), 3),
        "slowest": [{"n": r.get("n"), "ts": r.get("ts"), "tool": r.get("tool"), "file": r.get("file", ""),
                     "seconds": r["seconds"], "outcome": r.get("outcome")} for r in slowest],
        "failures": failures,
    }


# ---------------------------------------------------------------- decisions and A.5.2 coverage

def parse_decision(d: dict) -> dict:
    """Spec decision -> {id, kind, question, answer, confirmed, text, source}."""
    did = str(d.get("id", ""))
    text = str(d.get("text", ""))
    out = {"id": did, "kind": "rule", "question": None, "answer": None, "confirmed": None, "text": text,
           "source": d.get("source", "")}
    if _ANSWER_ID.match(did):
        out["kind"] = "answer"
        body = text
        confirmed = True
        if body.endswith(_DEFAULT_MARK):
            confirmed = False
            body = body[: -len(_DEFAULT_MARK)]
        m = re.match(r"^Q:\s*(.*?)\s+A:\s*(.*)$", body, re.S)
        if m:
            out["question"], out["answer"] = m.group(1).strip(), m.group(2).strip()
        else:
            out["answer"] = body.strip()
        out["confirmed"] = confirmed
    return out


def _bucket(results: dict[str, dict], decisions: list[dict]) -> dict:
    b = {"total": len(decisions), "followed": 0, "violated": 0, "unsure": 0, "notChecked": 0}
    for d in decisions:
        r = results.get(d["id"])
        ev = (r or {}).get("evidence") or ""
        if r is None or ev.startswith("ERROR:") or ev.lower().startswith("checker error:"):
            b["notChecked"] += 1
        elif r.get("verdict") in ("followed", "violated", "unsure"):
            b[r["verdict"]] += 1
        else:
            b["notChecked"] += 1
    b["coverage"] = round(b["followed"] / b["total"], 4) if b["total"] else None
    return b


def coverage(decisions: list[dict], check: dict | None) -> dict | None:
    """Intent coverage from a check that matches the current spec, or None ("Not checked yet")."""
    if not check or not decisions:
        return None
    results = {r.get("id"): r for r in check.get("results", []) if isinstance(r, dict)}
    answers = [d for d in decisions if d["kind"] == "answer"]
    return {
        "all": _bucket(results, decisions),
        "answers": _bucket(results, answers),
        "rules": _bucket(results, [d for d in decisions if d["kind"] == "rule"]),
        "confirmed": _bucket(results, [d for d in answers if d["confirmed"]]),
        "defaults": _bucket(results, [d for d in answers if not d["confirmed"]]),
    }


def latest_matching_check(checks: list[dict], spec_created_at: str | None) -> dict | None:
    match = [c for c in checks if spec_created_at and c.get("specCreatedAt") == spec_created_at]
    return match[-1] if match else None


# ---------------------------------------------------------------- A.5.3 blocked changes

def blocked_outcomes(calls: list[dict], final_added: set[str]) -> list[dict]:
    """For each deny/unchecked call: {n, status: fixed|in-final|not-retried, inFinal, total, lines}.

    `calls` are the issue's monitor rows in log order, each with its line number `n` and `change`.
    """
    out = []
    for i, r in enumerate(calls):
        if r.get("outcome") not in STOPPED:
            continue
        tool = r.get("tool", "")
        later = calls[i + 1:]
        lines = sorted(set(change_added_lines(r.get("change", ""), tool)) - _allowed_later(r, later))
        found = [l for l in lines if l in final_added]
        if tool == "Bash":
            retried = any(c.get("outcome") == "allow" and c.get("tool") == "Bash"
                          and c.get("sessionId", "") == r.get("sessionId", "") for c in later)
        else:
            retried = any(c.get("outcome") == "allow" and c.get("tool") in FILE_TOOLS
                          and c.get("file") == r.get("file") for c in later)
        if found:
            status = "in-final"
        elif retried:
            status = "fixed"
        else:
            status = "not-retried"
        out.append({"n": r.get("n"), "status": status, "inFinal": len(found), "total": len(lines),
                    "foundLines": found[:50]})
    return out


def _allowed_later(r: dict, later: list[dict]) -> set[str]:
    """Lines that a later allowed change to the same file also added.

    The Monitor checked and allowed those lines, so they are not blocked code. Without this, a blocked
    whole-file Write counts every line that the safe rewrite kept (imports, the unchanged logic) as
    "blocked code in the final diff" (DECISIONS 13).
    """
    if r.get("tool") not in FILE_TOOLS:
        return set()
    s: set[str] = set()
    for c in later:
        if c.get("outcome") == "allow" and c.get("tool") in FILE_TOOLS and c.get("file") == r.get("file"):
            s.update(change_added_lines(c.get("change", ""), c.get("tool", "")))
    return s


def blocked_line_set(calls: list[dict]) -> set[str]:
    s: set[str] = set()
    for i, r in enumerate(calls):
        if r.get("outcome") in STOPPED and r.get("tool") in FILE_TOOLS:
            s.update(set(change_added_lines(r.get("change", ""), r.get("tool", ""))) - _allowed_later(r, calls[i + 1:]))
    return s


# ---------------------------------------------------------------- A.5.4 agent code kept

def agent_code_kept(calls: list[dict], final_added: set[str]) -> dict:
    lines: set[str] = set()
    for r in calls:
        if r.get("outcome") == "allow" and r.get("tool") in FILE_TOOLS:
            lines.update(change_added_lines(r.get("change", ""), r.get("tool", "")))
    kept = sum(1 for l in lines if l in final_added)
    return {"kept": kept, "total": len(lines), "share": round(kept / len(lines), 4) if lines else None}
