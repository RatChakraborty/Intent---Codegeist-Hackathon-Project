"""Reads the dashboard's data sources (DISTILL_DASHBOARD_SPEC.md A.2). Standard library only.

Every file may be missing, empty, half-written or from an older version: bad lines are skipped,
never fatal. config.json url and token are never returned from here except by secret_config(),
which only serve.py's context write uses.
"""
from __future__ import annotations

import base64
import importlib.util
import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import adf
import metrics

SAFE_CONFIG_KEYS = ("model", "monitorModel", "mode", "ollama", "monitorFailClosed", "monitorTimeoutSeconds")
DEFAULT_OLLAMA = "http://localhost:11434"
JIRA_TTL = 30
JIRA_TIMEOUT = 10
MAX_DIFF_LINES_PER_FILE = 2000


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return rows
    for i, line in enumerate(text.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue  # a cut-off last line while a hook is writing, or junk
        if isinstance(row, dict):
            row["_n"] = i
            if row.get("tool") == "Bash" and row.get("file") == "-":
                row["file"] = ""  # monitor.describe shows Bash calls to the model as file "-"
            rows.append(row)
    return rows


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def safe_config(intent: Path) -> dict:
    raw = read_json(intent / "config.json")
    raw = raw if isinstance(raw, dict) else {}
    out = {k: raw.get(k) for k in SAFE_CONFIG_KEYS if k in raw}
    out.setdefault("ollama", DEFAULT_OLLAMA)
    out.setdefault("mode", "line")
    out.setdefault("model", "qwen3.5:4b")
    out["monitorFailClosed"] = raw.get("monitorFailClosed") is not False
    try:
        out["monitorTimeoutSeconds"] = float(raw.get("monitorTimeoutSeconds", 10))
    except (TypeError, ValueError):
        out["monitorTimeoutSeconds"] = 10.0
    return out


def secret_config(intent: Path) -> tuple[str, str]:
    """Web trigger url and token, for the server-side context write only. Never returned to the page."""
    raw = read_json(intent / "config.json")
    raw = raw if isinstance(raw, dict) else {}
    url = os.environ.get("INTENT_URL") or raw.get("url") or ""
    token = os.environ.get("INTENT_TOKEN") or raw.get("token") or ""
    return str(url), str(token)


def git(repo: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.decode("utf-8", "replace").strip() if out.returncode == 0 else None


def is_git(repo: Path) -> bool:
    return git(repo, "rev-parse", "--is-inside-work-tree") == "true"


def load_checker(repo: Path):
    """Imports the installed .intent/checker/check.py (A.2.4), or returns None."""
    path = repo / ".intent" / "checker" / "check.py"
    if not path.exists():
        return None
    try:
        spec = importlib.util.spec_from_file_location("intent_check_dashboard", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


def ollama_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


class Jira:
    """Optional Jira reads (A.2.5), cached 30 s."""

    def __init__(self):
        self.site = (os.environ.get("JIRA_SITE") or "").rstrip("/")
        email = os.environ.get("JIRA_EMAIL") or ""
        token = os.environ.get("JIRA_API_TOKEN") or ""
        self.enabled = bool(self.site and email and token)
        self._auth = "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode() if self.enabled else ""
        self._cache: dict[str, tuple[float, object]] = {}
        self._lock = threading.Lock()

    def _get(self, path: str):
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(path)
            if hit and now - hit[0] < JIRA_TTL:
                return hit[1]
        req = urllib.request.Request(self.site + path, headers={"Authorization": self._auth,
                                                                "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=JIRA_TIMEOUT) as r:
                value = {"ok": True, "data": json.loads(r.read().decode("utf-8"))}
        except urllib.error.HTTPError as e:
            value = {"ok": False, "status": e.code, "error": f"Jira answered {e.code}"}
        except Exception as e:
            value = {"ok": False, "status": None, "error": f"Jira not reachable ({type(e).__name__})"}
        with self._lock:
            self._cache[path] = (now, value)
        return value

    def issue(self, key: str):
        q = urllib.parse.quote(key)
        return self._get(f"/rest/api/3/issue/{q}?fields=summary,description,status,issuetype,project,"
                         f"reporter,created,updated")

    def trace(self, key: str):
        return self._get(f"/rest/api/3/issue/{urllib.parse.quote(key)}/properties/intent-trace")


def _spec_summary(spec: dict | None) -> tuple[str, str]:
    """Title and description from spec.json's Markdown: '# <summary> (<key>)', description, '## Decisions'."""
    text = (spec or {}).get("spec") or ""
    lines = text.splitlines()
    title, desc = "", []
    for i, line in enumerate(lines):
        if line.startswith("# ") and not title:
            title = line[2:].strip()
            key = (spec or {}).get("issueKey")
            if key and title.endswith(f"({key})"):
                title = title[: -len(f"({key})")].strip()
            continue
        if line.startswith("## "):
            break
        if title:
            desc.append(line)
    return title, "\n".join(desc).strip()


class Repo:
    def __init__(self, path: Path, jira: Jira | None = None):
        self.path = path.resolve()
        self.intent = self.path / ".intent"
        self.jira = jira or Jira()

    # ----- local files -----
    def spec(self) -> dict | None:
        s = read_json(self.intent / "spec.json")
        return s if isinstance(s, dict) else None

    def monitor_rows(self) -> list[dict]:
        return read_jsonl(self.intent / "monitor.log.jsonl")

    def call(self, n: int) -> dict | None:
        for r in self.monitor_rows():
            if r["_n"] == n:
                return r
        return None

    def default_issue(self) -> str | None:
        spec = self.spec()
        if spec and isinstance(spec.get("issueKey"), str):
            return spec["issueKey"]
        for src in (self.monitor_rows(), read_jsonl(self.intent / "checks.jsonl")):
            for r in reversed(src):
                if isinstance(r.get("issueKey"), str) and r["issueKey"]:
                    return r["issueKey"]
        return None

    def issue_rows(self, issue: str | None, spec: dict | None) -> list[dict]:
        created = (spec or {}).get("createdAt") if spec and spec.get("issueKey") == issue else None
        out = []
        for r in self.monitor_rows():
            key = r.get("issueKey")
            if key:
                if key == issue:
                    out.append(r)
            elif created is None or str(r.get("ts", "")) >= created:
                out.append(r)
        return out

    def diff(self) -> dict:
        """The final diff via the installed checker's collect_diff (A.2.4)."""
        if not is_git(self.path):
            return {"available": False, "reason": "Not a git repository: the code view is off.", "files": []}
        base = read_text(self.intent / "base")
        note = None
        if not base:
            base = git(self.path, "rev-parse", "HEAD")
            note = "No .intent/base: showing the diff against HEAD."
        checker = load_checker(self.path)
        try:
            if checker is not None:
                text, incomplete = checker.collect_diff(self.path, base)
            else:
                text = git(self.path, "diff", base or "HEAD") or ""
                incomplete = False
                note = (note + " " if note else "") + "Intent's checker is not installed: tracked files only."
        except Exception as e:
            return {"available": False, "reason": f"Could not read the diff ({type(e).__name__}).", "files": []}
        files = metrics.split_diff(text)
        return {"available": True, "base": base, "incomplete": bool(incomplete), "note": note, "text": text,
                "files": files}

    # ----- overview -----
    def overview(self, issue: str | None) -> dict:
        spec = self.spec()
        issue = issue or self.default_issue()
        if spec and spec.get("issueKey") != issue:
            spec_for_issue = None
        else:
            spec_for_issue = spec
        config = safe_config(self.intent)
        rows = self.issue_rows(issue, spec_for_issue)
        checks = [c for c in read_jsonl(self.intent / "checks.jsonl") if not issue or c.get("issueKey") == issue]
        sessions = read_jsonl(self.intent / "sessions.jsonl")
        lessons = [l for l in read_jsonl(self.intent / "lessons.jsonl") if not issue or l.get("issueKey") in (issue, None, "")]
        try:
            sent = int(read_text(self.intent / "lessons.sent") or 0)
        except ValueError:
            sent = 0
        all_lessons = read_jsonl(self.intent / "lessons.jsonl")
        sent_ns = {r["_n"] for r in all_lessons[:sent]}
        for l in lessons:
            l["uploaded"] = l["_n"] in sent_ns

        decisions = metrics.parse_decisions(spec_for_issue)
        latest = metrics.latest_matching_check(checks, spec_for_issue)
        diff = self.diff()
        final_added = metrics.final_added_set(diff["files"]) if diff["available"] else set()
        stats = metrics.monitor_stats(rows)
        blocked = {b["n"]: b for b in metrics.blocked_outcomes(rows, final_added)} if diff["available"] else {}

        calls = []
        for r in rows:
            c = {k: v for k, v in r.items() if k != "change"}
            c["n"] = r["_n"]
            c["hasChange"] = bool(r.get("change"))
            if r["_n"] in blocked:
                c["blockedStatus"] = blocked[r["_n"]]
            calls.append(c)

        title, desc = _spec_summary(spec_for_issue)
        ticket = {"key": issue, "summary": title, "description": desc, "status": None, "type": None,
                  "project": issue.split("-")[0] if issue and "-" in issue else None, "reporter": None,
                  "created": None, "source": "local"}
        trace = None
        jira_note = None
        if self.jira.enabled and issue:
            got = self.jira.issue(issue)
            if got.get("ok"):
                f = got["data"].get("fields") or {}
                ticket.update({
                    "summary": f.get("summary") or title,
                    "description": adf.to_text(f.get("description")),
                    "status": (f.get("status") or {}).get("name"),
                    "type": (f.get("issuetype") or {}).get("name"),
                    "project": (f.get("project") or {}).get("key") or ticket["project"],
                    "reporter": (f.get("reporter") or {}).get("displayName"),
                    "created": f.get("created"),
                    "source": "jira",
                })
            else:
                jira_note = got.get("error")
            t = self.jira.trace(issue)
            if t.get("ok"):
                trace = (t["data"] or {}).get("value")
            elif t.get("status") != 404 and not jira_note:
                jira_note = t.get("error")
        trace = trace if isinstance(trace, dict) else None

        warnings = []
        ollama = config.get("ollama") or DEFAULT_OLLAMA
        up = ollama_up(ollama)
        if not up:
            warnings.append("Ollama is not running: every file change will be blocked (fail-closed)."
                            if config["monitorFailClosed"] else
                            "Ollama is not running: the Monitor lets changes through unchecked.")
        timeouts = sum(1 for r in rows if r.get("outcome") == "unchecked" and r.get("failure") == "timeout")
        if timeouts:
            warnings.append(f"{timeouts} call{'s were' if timeouts != 1 else ' was'} blocked because the monitor timed out.")
        last_call = max((str(r.get("ts", "")) for r in rows), default="")
        last_check = max((str(c.get("ts", "")) for c in checks), default="")
        last_change = max((str(r.get("ts", "")) for r in rows
                           if r.get("outcome") in ("allow", "error") and r.get("tool") in metrics.FILE_TOOLS), default="")
        stale = bool(last_change and last_check and last_change > last_check)
        if stale:
            warnings.append("The Checker has not run since the last change.")
        in_final = sum(1 for b in blocked.values() if b["status"] == "in-final")
        if in_final:
            warnings.append(f"{in_final} blocked change{'s have' if in_final != 1 else ' has'} code in the final diff: review it.")
        if not spec_for_issue:
            warnings.append("No Intent spec in this repository: build one in the Intent panel in Jira.")
        if not rows:
            warnings.append("The Monitor has not seen any tool calls yet.")
        if not self.jira.enabled:
            jira_note = jira_note or "Set JIRA_SITE, JIRA_EMAIL and JIRA_API_TOKEN to show this."

        trace_spec_at = ((trace or {}).get("spec") or {}).get("createdAt")
        spec_drift = None
        if trace_spec_at and spec_for_issue and trace_spec_at != spec_for_issue.get("createdAt"):
            spec_drift = {"jira": trace_spec_at, "local": spec_for_issue.get("createdAt"),
                          "newer": "jira" if trace_spec_at > spec_for_issue.get("createdAt", "") else "local"}

        head = git(self.path, "rev-parse", "HEAD")
        building = False
        if last_call:
            try:
                from datetime import datetime, timezone
                t = datetime.fromisoformat(last_call.replace("Z", "+00:00"))
                building = (datetime.now(timezone.utc) - t).total_seconds() < 60
            except ValueError:
                pass
        return {
            "issue": ticket,
            "jiraNote": jira_note,
            "jiraEnabled": self.jira.enabled,
            "context": (trace or {}).get("context"),
            "gaps": (trace or {}).get("gaps"),
            "answers": ((trace or {}).get("spec") or {}).get("answers"),
            "feedback": (trace or {}).get("feedback"),
            "specDrift": spec_drift,
            "spec": {"issueKey": spec_for_issue.get("issueKey"), "createdAt": spec_for_issue.get("createdAt"),
                     "markdown": spec_for_issue.get("spec", ""), "decisions": decisions} if spec_for_issue else None,
            "sessions": sessions,
            "calls": calls,
            "monitorStats": stats,
            "checks": checks,
            "latestCheck": latest,
            "coverage": metrics.coverage(decisions, latest),
            "retention": metrics.agent_code_kept(rows, final_added) if diff["available"] else None,
            "blockedSummary": {"fixed": sum(1 for b in blocked.values() if b["status"] == "fixed"),
                               "inFinal": in_final,
                               "notRetried": sum(1 for b in blocked.values() if b["status"] == "not-retried")},
            "lessons": lessons,
            "models": {"asker": ((trace or {}).get("gaps") or {}).get("model"), "monitor": config.get("monitorModel"),
                       "checker": config.get("model"), "ollama": ollama, "ollamaUp": up},
            "config": config,
            "build": {"base": read_text(self.intent / "base"), "head": head,
                      "firstAt": min((str(r.get("ts")) for r in rows if r.get("ts")), default=None),
                      "lastAt": last_call or None, "modelSeconds": stats["totalSeconds"],
                      "isGit": diff["available"] or is_git(self.path)},
            "codeChangedSinceCheck": stale,
            "building": building,
            "warnings": warnings,
            "diffSummary": [{"file": f["file"], "added": f["added"], "removed": f["removed"]} for f in diff["files"]]
                           if diff["available"] else [],
            "diffNote": diff.get("note") or (None if diff["available"] else diff.get("reason")),
        }

    def diff_view(self) -> dict:
        d = self.diff()
        if not d["available"]:
            return {"available": False, "reason": d["reason"], "files": []}
        blocked = metrics.blocked_line_set(self.monitor_rows())
        files = []
        for f in d["files"]:
            lines = []
            for line in f["lines"]:
                added = (line.startswith("+") and not line.startswith("+++")) or (f["untracked"] and not line.startswith("+++ "))
                body = line[1:] if line.startswith("+") and not f["untracked"] else line
                n = metrics.normalize(body)
                lines.append({"t": line, "k": "add" if added else "del" if line.startswith("-") and not line.startswith("---") else
                              "hunk" if line.startswith("@@") else "meta" if line.startswith(("diff ", "index ", "---", "+++")) else "ctx",
                              "blocked": bool(added and metrics.keep_line(n) and n in blocked)})
            files.append({"file": f["file"], "added": f["added"], "removed": f["removed"], "untracked": f["untracked"],
                          "lines": lines[:MAX_DIFF_LINES_PER_FILE], "more": max(0, len(lines) - MAX_DIFF_LINES_PER_FILE),
                          "allLines": lines if len(lines) > MAX_DIFF_LINES_PER_FILE else None})
        return {"available": True, "base": d["base"], "incomplete": d["incomplete"], "note": d["note"], "files": files}


def draft_context(repo: Path) -> str:
    """A starting project summary built locally from the repository (A.4.10)."""
    parts = []
    readme = None
    for name in ("README.md", "README.rst", "README.txt", "README"):
        p = repo / name
        if p.exists():
            readme = p.read_text(encoding="utf-8", errors="replace")
            break
    if readme:
        lines = readme.splitlines()
        first, sections, cur, keep = [], [], None, False
        for line in lines:
            if line.startswith("#"):
                title = line.lstrip("#").strip().lower()
                if first and cur is None:
                    cur = []
                keep = any(w in title for w in ("api", "endpoint", "layout"))
                if keep:
                    sections.append(line)
                continue
            if cur is None:
                first.append(line)
            elif keep:
                sections.append(line)
        parts.append("Summary:\n" + "\n".join(first).strip())
        if sections:
            parts.append("\n".join(sections).strip())
    tops = sorted(p.name + "/" for p in repo.iterdir()
                  if p.is_dir() and not p.name.startswith(".") and p.name not in ("node_modules", "__pycache__"))
    if tops:
        parts.append("Top-level folders: " + ", ".join(tops))
    test = None
    if (repo / "package.json").exists():
        test = "npm test"
    elif (repo / "pyproject.toml").exists() or (repo / "tests").is_dir() or (repo / "pytest.ini").exists():
        test = "python3 -m pytest"
    elif (repo / "go.mod").exists():
        test = "go test ./..."
    if test:
        parts.append(f"Test command: {test}")
    return "\n\n".join(p for p in parts if p.strip())[:8000]
