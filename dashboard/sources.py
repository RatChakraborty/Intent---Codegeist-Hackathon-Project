"""Reading .intent files, git, the installed checker, Jira and Ollama (DISTILL_DASHBOARD_SPEC A.2).

Standard library only. Every reader tolerates missing, empty, half-written or old files.
The url and token in .intent/config.json are never returned from this module except by
`_web_trigger`, which only the server's context write uses and which never leaves the server.
"""
from __future__ import annotations

import base64
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PUBLIC_CONFIG_KEYS = ("model", "monitorModel", "mode", "ollama", "monitorFailClosed", "monitorTimeoutSeconds")
# Same defaults as checker/check.py _load_config and checker/monitor.py load_settings.
DEFAULTS = {"model": "qwen3.5:4b", "monitorModel": None, "mode": "line",
            "ollama": "http://localhost:11434", "monitorFailClosed": True, "monitorTimeoutSeconds": 10}
JIRA_TIMEOUT = 10
JIRA_CACHE_SECONDS = 30
OLLAMA_TIMEOUT = 2
HERE = Path(__file__).resolve().parent


# ---------------------------------------------------------------- files

def read_jsonl(path: Path) -> list[dict]:
    """Rows of a .jsonl file, each with its 1-based line number as `n`. Bad lines are skipped."""
    rows = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    row["n"] = i
                    rows.append(row)
    except OSError:
        pass
    return rows


def count_lines(path: Path) -> int:
    try:
        with open(path, "rb") as f:
            return sum(1 for _ in f)
    except OSError:
        return 0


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


def public_config(root: Path) -> dict:
    """The config keys the dashboard may show. url and token are never read into the result."""
    raw = read_json(root / ".intent" / "config.json")
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for k in PUBLIC_CONFIG_KEYS:
        v = raw.get(k)
        out[k] = v if v is not None and v != "" else DEFAULTS[k]
    env = {"model": "INTENT_MODEL", "ollama": "INTENT_OLLAMA", "mode": "INTENT_MODE",
           "monitorModel": "INTENT_MONITOR_MODEL"}
    for k, e in env.items():
        if os.environ.get(e):
            out[k] = os.environ[e]
    out["monitorModel"] = out["monitorModel"] or out["model"]
    out["monitorFailClosed"] = raw.get("monitorFailClosed") is not False
    out["monitorEnabled"] = raw.get("monitorEnabled") is not False and os.environ.get("INTENT_MONITOR") != "off"
    out["webTriggerSet"] = bool((raw.get("url") or os.environ.get("INTENT_URL"))
                                and (raw.get("token") or os.environ.get("INTENT_TOKEN")))
    return out


def _web_trigger(root: Path) -> tuple[str, str]:
    """(url, token) for the context write. Server-internal: never return these to the page."""
    raw = read_json(root / ".intent" / "config.json")
    raw = raw if isinstance(raw, dict) else {}
    return (os.environ.get("INTENT_URL") or raw.get("url") or "",
            os.environ.get("INTENT_TOKEN") or raw.get("token") or "")


def load_spec(root: Path) -> dict | None:
    spec = read_json(root / ".intent" / "spec.json")
    if not isinstance(spec, dict) or not isinstance(spec.get("issueKey"), str):
        return None
    if not isinstance(spec.get("decisions"), list):
        spec["decisions"] = []
    spec["decisions"] = [d for d in spec["decisions"] if isinstance(d, dict) and isinstance(d.get("id"), str)]
    return spec


# ---------------------------------------------------------------- checker

_checker_cache: dict[str, object] = {}


def load_checker(root: Path):
    """Imports <repo>/.intent/checker/check.py (as check.py imports monitor.py). Falls back to the
    checker in this project's checker/ folder. Returns (module, source) or (None, error)."""
    candidates = [(root / ".intent" / "checker" / "check.py", "installed"),
                  (HERE.parent / "checker" / "check.py", "project")]
    for path, source in candidates:
        if not path.is_file():
            continue
        key = str(path.resolve())
        if key in _checker_cache:
            return _checker_cache[key], source
        name = f"intent_dashboard_check_{len(_checker_cache)}"
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            continue
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        try:
            spec.loader.exec_module(mod)
        except Exception:  # a broken checker must not crash the page
            sys.modules.pop(name, None)
            continue
        _checker_cache[key] = mod
        return mod, source
    return None, "No Intent checker found in .intent/checker/."


# ---------------------------------------------------------------- git

def git(root: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.decode("utf-8", "replace").strip()


def is_git(root: Path) -> bool:
    return git(root, "rev-parse", "--is-inside-work-tree") == "true"


def final_diff(root: Path, base: str | None) -> dict:
    """{diff, incomplete, base, baseNote, error} using the checker's collect_diff."""
    if not is_git(root):
        return {"diff": "", "incomplete": False, "base": None, "error": "Not a git repository: the code view is off."}
    mod, _ = load_checker(root)
    note = None
    if not base:
        note = "No base commit recorded: showing the diff against HEAD."
    if mod is None:
        return {"diff": "", "incomplete": False, "base": base, "error": "No Intent checker found."}
    try:
        diff, incomplete = mod.collect_diff(root, base)
    except Exception as e:
        return {"diff": "", "incomplete": False, "base": base, "error": f"Could not read the diff: {type(e).__name__}"}
    return {"diff": diff, "incomplete": incomplete, "base": base, "baseNote": note, "error": None}


# ---------------------------------------------------------------- outbound requests

def _origin(url: str) -> str:
    p = urllib.parse.urlsplit(url)
    return f"{p.scheme}://{p.netloc}".lower()


class Outbound:
    """The only way this dashboard makes network requests (A.7): to JIRA_SITE, the configured
    Ollama URL and, for the context write only, the Intent web trigger."""

    def __init__(self):
        self.allowed: set[str] = set()

    def allow(self, url: str) -> None:
        if url:
            self.allowed.add(_origin(url))

    def open(self, req: urllib.request.Request | str, timeout: float):
        url = req.full_url if isinstance(req, urllib.request.Request) else req
        if _origin(url) not in self.allowed:
            raise PermissionError("outbound request to a host the dashboard may not contact")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return opener.open(req, timeout=timeout)


OUTBOUND = Outbound()


def ollama_status(url: str) -> dict:
    OUTBOUND.allow(url)
    try:
        with OUTBOUND.open(url.rstrip("/") + "/api/tags", OLLAMA_TIMEOUT) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        models = [m.get("name") for m in data.get("models", []) if isinstance(m, dict)]
        return {"up": True, "models": models}
    except Exception:
        return {"up": False, "models": []}


# ---------------------------------------------------------------- Jira

class Jira:
    def __init__(self, site: str | None = None, email: str | None = None, token: str | None = None):
        self.site = (site if site is not None else os.environ.get("JIRA_SITE", "")).rstrip("/")
        self._email = email if email is not None else os.environ.get("JIRA_EMAIL", "")
        self._token = token if token is not None else os.environ.get("JIRA_API_TOKEN", "")
        self._cache: dict[str, tuple[float, dict]] = {}
        self._lock = threading.Lock()
        if self.site:
            OUTBOUND.allow(self.site)

    @property
    def configured(self) -> bool:
        return bool(self.site and self._email and self._token)

    def _get(self, path: str) -> dict:
        """{ok, status, data, error}. Cached for 30 seconds."""
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(path)
            if hit and now - hit[0] < JIRA_CACHE_SECONDS:
                return hit[1]
        auth = base64.b64encode(f"{self._email}:{self._token}".encode()).decode()
        req = urllib.request.Request(self.site + path, headers={"Authorization": f"Basic {auth}",
                                                                 "Accept": "application/json"})
        try:
            with OUTBOUND.open(req, JIRA_TIMEOUT) as r:
                result = {"ok": True, "status": r.status, "data": json.loads(r.read().decode("utf-8", "replace")),
                          "error": None}
        except urllib.error.HTTPError as e:
            msg = {401: "Jira rejected the credentials (401).", 403: "No permission to read this issue (403).",
                   404: "Not found (404)."}.get(e.code, f"Jira answered {e.code}.")
            result = {"ok": False, "status": e.code, "data": None, "error": msg}
        except Exception as e:
            result = {"ok": False, "status": None, "data": None, "error": f"Could not reach Jira ({type(e).__name__})."}
        with self._lock:
            self._cache[path] = (now, result)
        return result

    def issue(self, key: str) -> dict:
        fields = "summary,description,status,issuetype,project,reporter,created,updated"
        return self._get(f"/rest/api/3/issue/{urllib.parse.quote(key)}?fields={fields}")

    def trace(self, key: str) -> dict:
        return self._get(f"/rest/api/3/issue/{urllib.parse.quote(key)}/properties/intent-trace")

    def issue_url(self, key: str) -> str | None:
        return f"{self.site}/browse/{urllib.parse.quote(key)}" if self.site else None


def write_context(root: Path, issue: str, text: str) -> dict:
    """POSTs project context through the Intent web trigger (A.10). Returns {ok, status, error};
    never the url or token."""
    url, token = _web_trigger(root)
    if not url or not token:
        return {"ok": False, "status": None,
                "error": "No Intent web trigger set in .intent/config.json, so context cannot be saved from here."}
    OUTBOUND.allow(url)
    body = json.dumps({"kind": "context", "issueKey": issue, "text": text}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "x-intent-token": token})
    try:
        with OUTBOUND.open(req, 15) as r:
            return {"ok": True, "status": r.status, "error": None}
    except urllib.error.HTTPError as e:
        msg = {400: "Jira refused the text (too long or bad request).", 401: "The Intent token was refused.",
               404: "This issue has no Intent spec, so its project's context cannot be set from here."}
        return {"ok": False, "status": e.code, "error": msg.get(e.code, f"The web trigger answered {e.code}.")}
    except Exception as e:
        return {"ok": False, "status": None, "error": f"Could not reach the web trigger ({type(e).__name__})."}
