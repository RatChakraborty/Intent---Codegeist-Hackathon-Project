import json

import sources
from conftest import SECRET_TOKEN, SECRET_URL


def test_read_jsonl_skips_bad_lines(repo):
    rows = sources.read_jsonl(repo / ".intent" / "monitor.log.jsonl")
    assert len(rows) == 7 and rows[-1]["_n"] == 6  # cut-off last line skipped
    assert rows[5]["file"] == ""  # Bash "-" normalized


def test_safe_config_never_has_secrets(repo):
    c = sources.safe_config(repo / ".intent")
    assert "url" not in c and "token" not in c
    assert c["monitorFailClosed"] is True and c["model"] == "qwen3.5:4b"


def test_overview_full(repo):
    o = sources.Repo(repo).overview(None)
    blob = json.dumps(o)
    assert SECRET_URL not in blob and SECRET_TOKEN not in blob
    assert o["issue"]["key"] == "DEMO-1" and o["issue"]["source"] == "local"
    assert o["issue"]["summary"].startswith("Send updates")
    # rows for DEMO-1 plus the old row without issueKey after the spec; OTHER-9 excluded
    assert [c["n"] for c in o["calls"]] == [0, 1, 2, 3, 4, 5]
    st = {c["n"]: c.get("blockedStatus", {}).get("status") for c in o["calls"]}
    assert st[1] == "fixed" and st[3] == "in-final" and st[4] == "not-retried"
    assert o["coverage"]["checked"] and o["coverage"]["all"]["followed"] == 1
    assert o["coverage"]["all"]["notChecked"] == 1 and o["coverage"]["all"]["violated"] == 1
    assert o["latestCheck"]["ts"] == "2026-12-20T10:20:00Z"
    assert [l["uploaded"] for l in o["lessons"]] == [True, False]
    assert any("timed out" in w for w in o["warnings"])
    assert any("final diff" in w for w in o["warnings"])
    assert any("Ollama is not running" in w for w in o["warnings"])
    assert o["retention"]["total"] == 2 and o["retention"]["kept"] == 2


def test_diff_view_marks_blocked_lines(repo):
    d = sources.Repo(repo).diff_view()
    assert d["available"]
    files = {f["file"]: f for f in d["files"]}
    assert "app/auth.py" in files and "app/hook.py" in files and "app/main.py" in files
    assert any(l["blocked"] for l in files["app/auth.py"]["lines"])
    assert not any(l["blocked"] for l in files["app/hook.py"]["lines"])


def test_no_spec_no_rows(tmp_path):
    (tmp_path / ".intent").mkdir()
    o = sources.Repo(tmp_path).overview(None)
    assert o["spec"] is None and o["calls"] == []
    assert any("No Intent spec" in w for w in o["warnings"])
    assert o["diffNote"] == "Not a git repository: the code view is off."


def test_draft_context(repo):
    text = sources.draft_context(repo)
    assert "A test service." in text and "## API" in text and "app/" in text
    assert len(text) <= 8000
