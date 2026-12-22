"""Dashboard metrics (DISTILL_DASHBOARD_SPEC.md A.5). Pure functions, standard library only."""
from __future__ import annotations

import re

FILE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
OUTCOMES = ("allow", "deny", "unchecked", "skipped", "error", "disabled")
_PUNCT_ONLY = re.compile(r"^[\W_]+$")
_DECISION = re.compile(r"^Q:\s*(?P<q>.*?)\s+A:\s*(?P<a>.*)$", re.S)
DEFAULT_SUFFIX = "(default, not confirmed)"


def normalize(line: str) -> str:
    return " ".join(line.split())


_BOILERPLATE = re.compile(
    r"^(import\s|from\s\S+\simport\s|#|//|/\*|\*|\"\"\"|'''|"
    r"(return|pass|break|continue|else:|try:|finally:|except\b|raise\b)[^=]{0,20}$)")


def keep_line(norm: str) -> bool:
    """A.5.3 step 2: skip short lines and lines that are only punctuation or a closing bracket.

    Also skips boilerplate (imports, comments, docstring quotes, short return/raise/else lines), which a
    blocked change and its safe rewrite share; matching them made a fixed block look unfixed
    (dashboard/DECISIONS.md 3).
    """
    return len(norm) >= 8 and not _PUNCT_ONLY.match(norm) and not _BOILERPLATE.match(norm)


def percentile(values: list[float], p: float) -> float | None:
    vals = sorted(v for v in values if isinstance(v, (int, float)))
    if not vals:
        return None
    k = (len(vals) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)
    return round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo), 3)


def monitor_stats(rows: list[dict]) -> dict:
    """A.5.1."""
    counts = {o: 0 for o in OUTCOMES}
    for r in rows:
        o = r.get("outcome")
        if o in counts:
            counts[o] += 1
    seconds = [r["seconds"] for r in rows if isinstance(r.get("seconds"), (int, float))]
    slowest = sorted((r for r in rows if isinstance(r.get("seconds"), (int, float))),
                     key=lambda r: r["seconds"], reverse=True)[:5]
    return {
        "counts": counts,
        "total": len(rows),
        "checked": counts["allow"] + counts["deny"],
        "stopped": counts["deny"] + counts["unchecked"],
        "wentThrough": counts["allow"],
        "quickPassed": counts["skipped"],
        "p50": percentile(seconds, 0.5),
        "p95": percentile(seconds, 0.95),
        "totalSeconds": round(sum(seconds), 3) if seconds else 0,
        "slowest": [{"n": r.get("_n"), "ts": r.get("ts"), "tool": r.get("tool"), "file": r.get("file", ""),
                     "seconds": r["seconds"], "outcome": r.get("outcome")} for r in slowest],
    }


def parse_decisions(spec: dict | None) -> list[dict]:
    """Splits spec decisions into answers (Q:/A:) and team rules."""
    out = []
    for d in (spec or {}).get("decisions") or []:
        if not isinstance(d, dict):
            continue
        did, text = str(d.get("id", "")), str(d.get("text", ""))
        m = _DECISION.match(text.strip())
        if m:
            answer = m.group("a").strip()
            confirmed = not answer.endswith(DEFAULT_SUFFIX)
            if not confirmed:
                answer = answer[: -len(DEFAULT_SUFFIX)].rstrip()
            out.append({"id": did, "kind": "answer", "question": m.group("q").strip(), "answer": answer,
                        "confirmed": confirmed, "text": text, "source": d.get("source", "")})
        else:
            out.append({"id": did, "kind": "rule", "question": None, "answer": None, "confirmed": None,
                        "text": text, "source": d.get("source", "")})
    return out


def latest_matching_check(checks: list[dict], spec: dict | None) -> dict | None:
    if not spec:
        return None
    created = spec.get("createdAt")
    matching = [c for c in checks if c.get("specCreatedAt") == created]
    return matching[-1] if matching else None


def _bucket(decisions: list[dict], results: dict) -> dict:
    total = len(decisions)
    followed = violated = unsure = not_checked = 0
    for d in decisions:
        r = results.get(d["id"])
        if not r or str(r.get("evidence", "")).startswith(("ERROR:", "checker error:")):
            not_checked += 1
        elif r.get("verdict") == "followed":
            followed += 1
        elif r.get("verdict") == "violated":
            violated += 1
        else:
            unsure += 1
    return {"total": total, "followed": followed, "violated": violated, "unsure": unsure,
            "notChecked": not_checked, "coverage": round(followed / total, 4) if total else None}


def coverage(decisions: list[dict], check: dict | None) -> dict:
    """A.5.2. Returns {checked: False} when no check matches the current spec."""
    if check is None:
        return {"checked": False, "all": None, "answers": None, "rules": None, "confirmed": None, "defaults": None}
    results = {r.get("id"): r for r in check.get("results") or [] if isinstance(r, dict)}
    answers = [d for d in decisions if d["kind"] == "answer"]
    return {
        "checked": True,
        "checkedAt": check.get("ts"),
        "all": _bucket(decisions, results),
        "answers": _bucket(answers, results),
        "rules": _bucket([d for d in decisions if d["kind"] == "rule"], results),
        "confirmed": _bucket([d for d in answers if d["confirmed"]], results),
        "defaults": _bucket([d for d in answers if not d["confirmed"]], results),
    }


def split_diff(diff: str) -> list[dict]:
    """Splits collect_diff output per file. Untracked files are '+++ <path>' then raw content
    (no '--- ' line before, no '+' prefixes), as in check.py diff_stats."""
    files: list[dict] = []
    cur = None
    raw = False
    previous = ""
    for line in diff.splitlines():
        if line.startswith("diff --git"):
            raw = False
            cur = {"file": line.split(" b/", 1)[-1] if " b/" in line else line[11:], "lines": [line],
                   "added": 0, "removed": 0, "untracked": False, "addedLines": []}
            files.append(cur)
        elif line.startswith("+++ ") and not previous.startswith("--- "):
            raw = True
            cur = {"file": line[4:].strip(), "lines": [line], "added": 0, "removed": 0, "untracked": True,
                   "addedLines": []}
            files.append(cur)
        elif cur is None:
            pass
        elif raw:
            cur["lines"].append(line)
            cur["added"] += 1
            cur["addedLines"].append(line)
        else:
            cur["lines"].append(line)
            if line.startswith("+++ "):
                name = line[4:].strip()
                if name != "/dev/null":
                    cur["file"] = name[2:] if name.startswith("b/") else name
            elif line.startswith("--- "):
                pass
            elif line.startswith("+"):
                cur["added"] += 1
                cur["addedLines"].append(line[1:])
            elif line.startswith("-"):
                cur["removed"] += 1
        previous = line
    return files


def final_added_set(files: list[dict]) -> set[str]:
    out = set()
    for f in files:
        for line in f["addedLines"]:
            n = normalize(line)
            if keep_line(n):
                out.add(n)
    return out


def change_added_lines(row: dict) -> list[str]:
    """Lines a monitor change would add: '+' lines of a unified diff, or the whole Bash command."""
    change = row.get("change") or ""
    if row.get("tool") == "Bash":
        return [change] if change else []
    raw = change.splitlines()
    if raw and raw[0] == "(new file)":  # monitor.describe: a Write to a new file is the raw content
        return raw[1:]
    if row.get("tool") == "NotebookEdit":
        return raw
    lines = []
    for line in change.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            lines.append(line[1:])
    return lines


def _norm_set(lines: list[str]) -> set[str]:
    out = set()
    for line in lines:
        n = normalize(line)
        if keep_line(n):
            out.add(n)
    return out


def blocked_outcomes(rows: list[dict], final_added: set[str]) -> list[dict]:
    """A.5.3, one entry per deny/unchecked row (rows carry their line number as _n)."""
    out = []
    for i, r in enumerate(rows):
        if r.get("outcome") not in ("deny", "unchecked"):
            continue
        wanted = _norm_set(change_added_lines(r))
        found = sum(1 for n in wanted if n in final_added)
        later = rows[i + 1:]
        if r.get("tool") == "Bash":
            retried = any(x.get("outcome") == "allow" and x.get("tool") == "Bash" and
                          x.get("sessionId", "") == r.get("sessionId", "") for x in later)
        else:
            retried = any(x.get("outcome") == "allow" and x.get("file") and x.get("file") == r.get("file")
                          for x in later)
        if found > 0:
            status = "in-final"
        elif retried:
            status = "fixed"
        else:
            status = "not-retried"
        out.append({"n": r.get("_n"), "status": status, "blockedLinesInFinal": found,
                    "blockedLinesTotal": len(wanted), "hasChange": bool(r.get("change"))})
    return out


def blocked_line_set(rows: list[dict]) -> set[str]:
    s = set()
    for r in rows:
        if r.get("outcome") in ("deny", "unchecked") and r.get("tool") != "Bash":
            s |= _norm_set(change_added_lines(r))
    return s


def agent_code_kept(rows: list[dict], final_added: set[str]) -> dict:
    """A.5.4."""
    lines: set[str] = set()
    for r in rows:
        if r.get("outcome") == "allow" and r.get("tool") in FILE_TOOLS:
            lines |= _norm_set(change_added_lines(r))
    kept = sum(1 for n in lines if n in final_added)
    return {"kept": kept, "total": len(lines), "share": round(kept / len(lines), 4) if lines else None}
