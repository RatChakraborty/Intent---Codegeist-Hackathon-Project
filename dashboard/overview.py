"""Builds the /api/overview object (DISTILL_DASHBOARD_SPEC A.3.1). The page only displays it."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import adf
import metrics
import sources

BUILDING_SECONDS = 60
MAX_CONTEXT_PREVIEW = 2000


def parse_ts(ts) -> datetime | None:
    if not isinstance(ts, str) or not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _after(ts, ref) -> bool:
    a, b = parse_ts(ts), parse_ts(ref)
    return bool(a and b and a >= b)


def _later(a, b) -> bool:
    x, y = parse_ts(a), parse_ts(b)
    return bool(x and (y is None or x > y))


def pick_issue(root: Path, wanted: str | None) -> str | None:
    if wanted:
        return wanted
    spec = sources.load_spec(root)
    if spec:
        return spec["issueKey"]
    for name in ("monitor.log.jsonl", "checks.jsonl", "lessons.jsonl"):
        for row in reversed(sources.read_jsonl(root / ".intent" / name)):
            if isinstance(row.get("issueKey"), str) and row["issueKey"]:
                return row["issueKey"]
    return None


def issue_calls(rows: list[dict], issue: str | None, spec: dict | None) -> list[dict]:
    """Rows for this issue, plus older rows without issueKey whose time is after spec.createdAt."""
    created = spec.get("createdAt") if spec and spec.get("issueKey") == issue else None
    out = []
    for r in rows:
        key = r.get("issueKey")
        if isinstance(key, str) and key:
            if key == issue:
                out.append(r)
        elif created is None and spec is None:
            out.append(r)  # no spec at all: show every row
        elif created and _after(r.get("ts"), created):
            out.append(r)
    return out


def _short(text, n: int) -> str:
    text = text if isinstance(text, str) else ""
    return text if len(text) <= n else text[: n - 1] + "…"


def _issue_from_spec(spec: dict | None, key: str | None) -> dict:
    summary, description = None, ""
    if spec and isinstance(spec.get("spec"), str):
        lines = spec["spec"].splitlines()
        if lines and lines[0].startswith("# "):
            title = lines[0][2:].strip()
            m = re.match(r"^(.*)\s+\(([A-Z][A-Z0-9_]*-\d+)\)$", title)
            summary = m.group(1) if m else title
            body = []
            for l in lines[1:]:
                if l.startswith("## "):
                    break
                body.append(l)
            description = "\n".join(body).strip()
    return {"key": key, "summary": summary, "description": description, "status": None, "type": None,
            "project": key.split("-")[0] if key and "-" in key else None, "reporter": None,
            "created": None, "updated": None, "source": "local"}


def _issue_from_jira(data: dict, key: str) -> dict:
    f = data.get("fields") or {}

    def name(x, attr="name"):
        return x.get(attr) if isinstance(x, dict) else None

    return {"key": data.get("key") or key, "summary": f.get("summary"), "description": adf.to_text(f.get("description")),
            "status": name(f.get("status")), "type": name(f.get("issuetype")),
            "project": name(f.get("project"), "key"), "reporter": name(f.get("reporter"), "displayName"),
            "created": f.get("created"), "updated": f.get("updated"), "source": "jira"}


def _group_calls(calls: list[dict]) -> list[dict]:
    """Timeline entries: runs of allow/skipped/error/disabled collapse; each deny/unchecked is its own."""
    events, run = [], []

    def flush():
        if run:
            events.append({"ts": run[0].get("ts"), "endTs": run[-1].get("ts"), "kind": "calls",
                           "title": f"{len(run)} call{'s' if len(run) != 1 else ''} went through",
                           "count": len(run), "calls": [r.get("n") for r in run], "anchor": "monitor"})
            run.clear()

    for r in calls:
        if r.get("outcome") in metrics.STOPPED:
            flush()
            what = r.get("category") or (f"could not be checked ({r.get('failure')})" if r.get("outcome") == "unchecked"
                                         else "blocked")
            target = r.get("file") if r.get("file") not in ("", "-", None) else _short(r.get("change", ""), 80)
            events.append({"ts": r.get("ts"), "kind": "stopped", "title": f"Stopped: {what}",
                           "detail": f"{r.get('tool')} {target}".strip(), "n": r.get("n"),
                           "anchor": f"call-{r.get('n')}"})
        else:
            run.append(r)
    flush()
    return events


def build(root: Path, issue: str | None, jira: sources.Jira, ollama: dict | None = None) -> dict:
    intent = root / ".intent"
    config = sources.public_config(root)
    spec = sources.load_spec(root)
    if spec and issue and spec["issueKey"] != issue:
        local_spec = None
    else:
        local_spec = spec
    all_rows = sources.read_jsonl(intent / "monitor.log.jsonl")
    calls = issue_calls(all_rows, issue, local_spec)
    checks = [c for c in sources.read_jsonl(intent / "checks.jsonl") if not issue or c.get("issueKey") == issue]
    result = sources.read_json(intent / "result.json")
    base = sources.read_text(intent / "base") or None
    warnings: list[str] = []

    # Jira ------------------------------------------------------------------
    issue_info = _issue_from_spec(local_spec, issue)
    trace, jira_note = None, None
    if jira.configured and issue:
        ji = jira.issue(issue)
        if ji["ok"]:
            issue_info = _issue_from_jira(ji["data"], issue)
        else:
            jira_note = ji["error"]
        jt = jira.trace(issue)
        if jt["ok"] and isinstance(jt["data"], dict) and isinstance(jt["data"].get("value"), dict):
            trace = jt["data"]["value"]
        elif jt["status"] != 404 and jt["error"] and not jira_note:
            jira_note = jt["error"]
    elif not jira.configured:
        jira_note = "Set JIRA_SITE, JIRA_EMAIL and JIRA_API_TOKEN to show this."
    issue_info["url"] = jira.issue_url(issue) if issue else None

    # Spec and decisions -------------------------------------------------------
    decisions = [metrics.parse_decision(d) for d in (local_spec or {}).get("decisions", [])]
    spec_out = None
    if local_spec:
        spec_out = {"issueKey": local_spec["issueKey"], "createdAt": local_spec.get("createdAt"),
                    "markdown": local_spec.get("spec") if isinstance(local_spec.get("spec"), str) else "",
                    "decisions": decisions}
    spec_times = None
    tspec = (trace or {}).get("spec") if isinstance((trace or {}).get("spec"), dict) else None
    if tspec and local_spec and tspec.get("createdAt") and tspec.get("createdAt") != local_spec.get("createdAt"):
        newer = _later(tspec.get("createdAt"), local_spec.get("createdAt"))
        spec_times = {"jira": tspec.get("createdAt"), "local": local_spec.get("createdAt"),
                      "note": f"The spec in Jira is {'newer' if newer else 'older'} than the one in this repository."}

    # Questions table ---------------------------------------------------------
    gaps = (trace or {}).get("gaps") if isinstance((trace or {}).get("gaps"), dict) else None
    answers_by_q = {}
    for a in (tspec or {}).get("answers", []) or []:
        if isinstance(a, dict) and isinstance(a.get("question"), str):
            answers_by_q[metrics.normalize(a["question"]).lower()] = a
    for d in decisions:
        if d["kind"] == "answer" and d["question"]:
            answers_by_q.setdefault(metrics.normalize(d["question"]).lower(),
                                    {"question": d["question"], "answer": d["answer"], "confirmed": d["confirmed"]})
    questions = []
    source_qs = (gaps or {}).get("questions") if gaps else None
    if isinstance(source_qs, list) and source_qs:
        for q in source_qs:
            if not isinstance(q, dict):
                continue
            a = answers_by_q.get(metrics.normalize(str(q.get("question", ""))).lower())
            questions.append({"question": q.get("question"), "options": q.get("options") or [], "why": q.get("why"),
                              "recommended": q.get("recommended"),
                              "answer": a.get("answer") if a else None,
                              "confirmed": a.get("confirmed") if a else None, "skipped": a is None})
        questions_source = "jira"
    else:
        for d in decisions:
            if d["kind"] == "answer":
                questions.append({"question": d["question"], "options": [], "why": None, "recommended": None,
                                  "answer": d["answer"], "confirmed": d["confirmed"], "skipped": False})
        questions_source = "spec"

    # Final diff and metrics ----------------------------------------------------
    fd = sources.final_diff(root, base)
    files = metrics.split_diff(fd["diff"]) if fd["diff"] else []
    final_added = metrics.final_added_set(files)
    blocked = metrics.blocked_outcomes(calls, final_added)
    blocked_by_n = {b["n"]: b for b in blocked}
    kept = metrics.agent_code_kept(calls, final_added)
    stats = metrics.monitor_stats(calls)
    latest = metrics.latest_matching_check(checks, local_spec.get("createdAt") if local_spec else None)
    if latest is None and isinstance(result, dict) and local_spec and \
            result.get("specCreatedAt") == local_spec.get("createdAt") and result.get("issueKey") == issue:
        latest = {**result, "ts": result.get("checkedAt"), "fromResultJson": True}
    cov = metrics.coverage(decisions, latest)
    fixed = sum(1 for b in blocked if b["status"] == "fixed")

    call_rows = []
    for r in calls:
        row = {k: v for k, v in r.items() if k != "change"}
        row["hasChange"] = bool(r.get("change"))
        if r.get("n") in blocked_by_n:
            row["blocked"] = blocked_by_n[r["n"]]
        call_rows.append(row)

    # Sessions and lessons -----------------------------------------------------------
    session_ids = {r.get("sessionId") for r in calls if r.get("sessionId")}
    created = local_spec.get("createdAt") if local_spec else None
    sessions = [s for s in sources.read_jsonl(intent / "sessions.jsonl")
                if s.get("sessionId") in session_ids or (created and _after(s.get("ts"), created)) or not local_spec]
    sent = 0
    try:
        sent = int((sources.read_text(intent / "lessons.sent") or "0").split()[0])
    except (ValueError, IndexError):
        sent = 0
    lessons = []
    for l in sources.read_jsonl(intent / "lessons.jsonl"):
        if issue and l.get("issueKey") not in (issue, "", None):
            continue
        given = any(s.get("lessonsInjected", 0) > 0 and _after(s.get("ts"), l.get("ts")) for s in sessions)
        lessons.append({**l, "uploaded": l["n"] <= sent, "givenToClaude": given})

    # Models -----------------------------------------------------------------------------
    ollama = ollama if ollama is not None else sources.ollama_status(config["ollama"])
    models = {"asker": (gaps or {}).get("model"), "monitor": config["monitorModel"], "checker": config["model"],
              "ollama": ollama, "ollamaUrl": config["ollama"], "mode": config["mode"],
              "monitorFailClosed": config["monitorFailClosed"], "monitorTimeoutSeconds": config["monitorTimeoutSeconds"],
              "monitorEnabled": config["monitorEnabled"], "webTriggerSet": config["webTriggerSet"]}
    for m in (config["monitorModel"], config["model"]):
        if ollama["up"] and m and ollama["models"] and not any(x == m or x == m + ":latest" for x in ollama["models"]):
            warnings.append(f"Ollama is running but the model {m} is not pulled (ollama pull {m}).")

    # Warnings ---------------------------------------------------------------------------
    if not ollama["up"]:
        if config["monitorFailClosed"]:
            warnings.insert(0, "Ollama is not running: every file change will be blocked (fail-closed).")
        else:
            warnings.insert(0, "Ollama is not running: changes go through unchecked (fail-closed is off).")
    last_call = calls[-1].get("ts") if calls else None
    last_check = checks[-1].get("ts") if checks else None
    if local_spec and last_call and _later(last_call, last_check):
        warnings.append("The Checker has not run since the last change." if checks else
                        "The Checker has not run yet for this spec.")
    for key, n in sorted(stats["failures"].items()):
        outcome, failure = key.split(":", 1)
        label = {"timeout": "the monitor timed out", "unavailable": "the monitor model was not available",
                 "unusable": "the monitor's answer could not be used"}.get(failure, failure)
        what = "blocked" if outcome == "unchecked" else "let through unchecked"
        warnings.append(f"{n} call{'s were' if n != 1 else ' was'} {what} because {label}.")
    in_final = sum(1 for b in blocked if b["status"] == "in-final")
    if in_final:
        warnings.append(f"{in_final} blocked change{'s have' if in_final != 1 else ' has'} code in the final diff: review {'them' if in_final != 1 else 'it'}.")
    if fd.get("baseNote"):
        warnings.append(fd["baseNote"])
    if fd.get("incomplete"):
        warnings.append("The diff is larger than the Checker reads: some files are not included.")

    # Timeline ---------------------------------------------------------------------------
    timeline = []
    if issue_info.get("created"):
        timeline.append({"ts": issue_info["created"], "kind": "ticket", "title": "Ticket created", "anchor": "ticket"})
    ctx = (trace or {}).get("context") if isinstance((trace or {}).get("context"), dict) else None
    if ctx and ctx.get("updatedAt"):
        first = "\n".join((ctx.get("text") or "").splitlines()[:2])
        timeline.append({"ts": ctx["updatedAt"], "kind": "context", "title": "Project context saved",
                         "detail": _short(first, 160), "anchor": "ticket"})
    if gaps and gaps.get("at"):
        nq = len(gaps.get("questions") or [])
        nr = len(gaps.get("appliedRules") or [])
        timeline.append({"ts": gaps["at"], "kind": "gaps",
                         "title": f"Find gaps: {nq} question{'s' if nq != 1 else ''}, {nr} team rule{'s' if nr != 1 else ''} applied",
                         "anchor": "questions"})
    if local_spec and local_spec.get("createdAt"):
        k = sum(1 for d in decisions if d["kind"] == "answer" and not d["confirmed"])
        timeline.append({"ts": local_spec["createdAt"], "kind": "spec",
                         "title": f"Spec built: {len(decisions)} decision{'s' if len(decisions) != 1 else ''}, {k} default{'s' if k != 1 else ''} nobody confirmed",
                         "anchor": "questions"})
    for s in sessions:
        n = s.get("lessonsInjected") or 0
        timeline.append({"ts": s.get("ts"), "kind": "session", "title": "Claude Code session started",
                         "detail": f"{n} lesson{'s' if n != 1 else ''} from earlier blocks given to Claude", "anchor": "lessons"})
    timeline.extend(_group_calls(calls))
    for c in checks:
        res = c.get("results") or []
        counts = {v: sum(1 for r in res if isinstance(r, dict) and r.get("verdict") == v) for v in metrics.VERDICTS}
        detail = f"{counts['followed']} followed, {counts['violated']} violated, {counts['unsure']} unsure"
        if c.get("blocked"):
            detail += ". Sent Claude back to fix a violation."
        timeline.append({"ts": c.get("ts"), "kind": "check", "title": "Checker run", "detail": detail, "anchor": "checker"})
    uploaded = [l for l in lessons if l["uploaded"]]
    if uploaded:
        timeline.append({"ts": uploaded[-1].get("ts"), "kind": "lessons",
                         "title": f"{len(uploaded)} lesson{'s' if len(uploaded) != 1 else ''} uploaded to Jira as proposed rules",
                         "anchor": "lessons"})
    fb = (trace or {}).get("feedback") if isinstance((trace or {}).get("feedback"), dict) else None
    if fb and fb.get("at"):
        n = len(fb.get("questions") or [])
        timeline.append({"ts": fb["at"], "kind": "feedback", "title": f"Review: {n} question{'s' if n != 1 else ''} asked",
                         "anchor": "questions"})
    timeline.sort(key=lambda e: (parse_ts(e.get("ts")) or datetime.min.replace(tzinfo=timezone.utc)))

    # Span and status ----------------------------------------------------------------------
    now = datetime.now(timezone.utc)
    last = parse_ts(last_call)
    building = bool(last and (now - last).total_seconds() <= BUILDING_SECONDS)
    times = [parse_ts(r.get("ts")) for r in calls] + [parse_ts(c.get("ts")) for c in checks]
    times = [t for t in times if t]
    head = sources.git(root, "rev-parse", "HEAD") if sources.is_git(root) else None

    return {
        "issue": issue_info,
        "jiraNote": jira_note,
        "context": {k: (_short(v, MAX_CONTEXT_PREVIEW) if k == "text" else v) for k, v in ctx.items()} if ctx else None,
        "gaps": {"at": gaps.get("at"), "model": gaps.get("model"), "appliedRules": gaps.get("appliedRules") or []} if gaps else None,
        "questions": questions,
        "questionsSource": questions_source,
        "answers": (tspec or {}).get("answers") if tspec else None,
        "feedback": fb,
        "spec": spec_out,
        "specTimes": spec_times,
        "sessions": sessions,
        "calls": call_rows,
        "monitorStats": stats,
        "checks": checks,
        "latestCheck": latest,
        "coverage": cov,
        "stoppedFixed": fixed,
        "retention": kept,
        "blockedSummary": {"fixed": fixed, "inFinal": in_final,
                           "notRetried": sum(1 for b in blocked if b["status"] == "not-retried")},
        "lessons": lessons,
        "models": models,
        "warnings": warnings,
        "timeline": timeline,
        "codeChangedSinceCheck": bool(local_spec and last_call and checks and _later(last_call, last_check)),
        "building": building,
        "lastActivity": last_call,
        "build": {"base": base, "head": head, "from": min(times).isoformat() if times else None,
                  "to": max(times).isoformat() if times else None,
                  "modelSeconds": round(stats["totalSeconds"] + sum(c.get("seconds") or 0 for c in checks), 1),
                  "isGit": sources.is_git(root), "diffError": fd.get("error"),
                  "diffFiles": len(files),
                  "diffAdded": sum(f["added"] for f in files), "diffRemoved": sum(f["removed"] for f in files)},
        "hasSpec": local_spec is not None,
    }


def diff_view(root: Path, issue: str | None) -> dict:
    """/api/diff: the final diff per file, lines from blocked changes marked."""
    intent = root / ".intent"
    base = sources.read_text(intent / "base") or None
    fd = sources.final_diff(root, base)
    files = metrics.split_diff(fd["diff"]) if fd["diff"] else []
    spec = sources.load_spec(root)
    calls = issue_calls(sources.read_jsonl(intent / "monitor.log.jsonl"), issue,
                        spec if spec and spec["issueKey"] == issue else None)
    marked = metrics.blocked_line_set(calls)
    for f in files:
        for l in f["lines"]:
            if l["t"] == "+" and metrics.normalize(l["text"]) in marked:
                l["blocked"] = True
    return {"files": files, "incomplete": fd.get("incomplete"), "error": fd.get("error"),
            "baseNote": fd.get("baseNote")}


def call_detail(root: Path, n: int) -> dict | None:
    for r in sources.read_jsonl(root / ".intent" / "monitor.log.jsonl"):
        if r.get("n") == n:
            return r
    return None
