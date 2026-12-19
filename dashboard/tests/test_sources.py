import json

import fixture
import overview
import pytest
import sources


def jira_off():
    return sources.Jira(site="", email="", token="")


def test_read_jsonl_skips_cut_off_and_bad_lines(tmp_path):
    p = tmp_path / "x.jsonl"
    p.write_text('{"a": 1}\nnot json\n[1,2]\n\n{"b": 2}\n{"cut": ', encoding="utf-8")
    rows = sources.read_jsonl(p)
    assert [(r["n"], r.get("a"), r.get("b")) for r in rows] == [(1, 1, None), (5, None, 2)]
    assert sources.read_jsonl(tmp_path / "missing.jsonl") == []


def test_public_config_never_contains_url_or_token(repo):
    cfg = sources.public_config(repo)
    assert "url" not in cfg and "token" not in cfg
    assert fixture.SECRET_TOKEN not in json.dumps(cfg) and fixture.SECRET_URL not in json.dumps(cfg)
    assert cfg["webTriggerSet"] is True and cfg["monitorModel"] == "qwen3.5:2b"


def test_overview_from_fixture(repo):
    o = overview.build(repo, "DEMO-1", jira_off(), ollama={"up": False, "models": []})
    status = {c["n"]: c.get("blocked", {}).get("status") for c in o["calls"]}
    assert status[2] == "fixed" and status[4] == "in-final" and status[5] == "not-retried"
    assert all(c.get("issueKey") in ("DEMO-1", None) for c in o["calls"])  # OTHER-9 left out
    assert 1 in status  # old-format row without issueKey after spec.createdAt is included
    assert o["retention"] == {"kept": 3, "total": 4, "share": 0.75}
    assert o["coverage"]["all"]["followed"] == 2 and o["coverage"]["all"]["total"] == 4
    assert o["issue"]["source"] == "local" and o["issue"]["summary"] == "Send task updates to a webhook"
    assert o["jiraNote"].startswith("Set JIRA_SITE")
    assert any("fail-closed" in w for w in o["warnings"])
    assert [l["uploaded"] for l in o["lessons"]] == [True, False]
    assert all(l["givenToClaude"] for l in o["lessons"])
    assert all("change" not in c for c in o["calls"])
    kinds = [e["kind"] for e in o["timeline"]]
    assert kinds.count("stopped") == 3 and "spec" in kinds and "check" in kinds


def test_edge_cases(tmp_path):
    empty = tmp_path / "nothing"
    (empty / ".intent").mkdir(parents=True)
    o = overview.build(empty, None, jira_off(), ollama={"up": True, "models": []})
    assert o["hasSpec"] is False and o["calls"] == [] and o["coverage"] is None
    assert o["build"]["isGit"] is False
    assert overview.diff_view(empty, None)["error"] == "Not a git repository: the code view is off."


def test_no_base_uses_head(repo):
    (repo / ".intent" / "base").unlink()
    o = overview.build(repo, "DEMO-1", jira_off(), ollama={"up": True, "models": []})
    assert any("against HEAD" in w for w in o["warnings"])


def test_jira_trace_is_used(repo, monkeypatch):
    trace = {"v": 1, "issueKey": "DEMO-1", "context": {"updatedAt": "2026-12-19T17:00:00Z", "source": "agent", "text": "Flask app"},
             "gaps": {"at": "2026-12-19T17:30:00Z", "model": "claude-sonnet-5-5",
                      "questions": [{"question": "Verify TLS certificates?", "options": ["Always", "Never"], "why": "w", "recommended": 0},
                                    {"question": "Unanswered one?", "options": ["a", "b"], "recommended": 1}],
                      "appliedRules": [{"id": "r-tls", "text": "Keep TLS on", "source": "baseline"}]},
             "spec": {"createdAt": "2026-12-19T19:00:00Z", "answers": [], "ruleIds": []}}
    issue = {"key": "DEMO-1", "fields": {"summary": "From Jira", "description": {"type": "doc", "content": [
        {"type": "paragraph", "content": [{"type": "text", "text": "ADF body"}]}]},
        "status": {"name": "To Do"}, "issuetype": {"name": "Task"}, "project": {"key": "DEMO"},
        "reporter": {"displayName": "R"}, "created": "2026-12-19T16:00:00Z"}}
    j = sources.Jira(site="https://jira.example.invalid", email="e", token="t")
    monkeypatch.setattr(j, "issue", lambda k: {"ok": True, "status": 200, "data": issue, "error": None})
    monkeypatch.setattr(j, "trace", lambda k: {"ok": True, "status": 200, "data": {"key": "intent-trace", "value": trace}, "error": None})
    o = overview.build(repo, "DEMO-1", j, ollama={"up": True, "models": []})
    assert o["issue"]["summary"] == "From Jira" and o["issue"]["description"] == "ADF body"
    assert o["questionsSource"] == "jira"
    q = {x["question"]: x for x in o["questions"]}
    assert q["Verify TLS certificates?"]["confirmed"] is True and q["Verify TLS certificates?"]["recommended"] == 0
    assert q["Unanswered one?"]["skipped"] is True
    assert o["models"]["asker"] == "claude-sonnet-5-5"
    assert "newer" in o["specTimes"]["note"]
    assert o["issue"]["url"] == "https://jira.example.invalid/browse/DEMO-1"


def test_outbound_only_to_allowed_hosts():
    ob = sources.Outbound()
    ob.allow("http://localhost:11434")
    with pytest.raises(PermissionError):
        ob.open("https://evil.example/collect", 1)


def test_write_context_without_trigger(tmp_path):
    (tmp_path / ".intent").mkdir()
    r = sources.write_context(tmp_path, "DEMO-1", "text")
    assert r["ok"] is False and "web trigger" in r["error"]
