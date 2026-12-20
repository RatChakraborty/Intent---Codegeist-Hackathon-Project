import metrics


def test_normalize_and_significant():
    assert metrics.normalize("   a   b\tc  ") == "a b c"
    assert not metrics.significant("x = 1")
    assert not metrics.significant("});")
    assert not metrics.significant("}}}}}}}}}}")
    assert metrics.significant("return response")


def test_change_added_lines_formats():
    udiff = "--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-old line here\n+requests.get(url, verify=False)\n+}\n"
    assert metrics.change_added_lines(udiff, "Edit") == ["requests.get(url, verify=False)"]
    new_file = "(new file)\nAPI_KEY = 'secret-value-123'\n... (3 more lines not shown)"
    assert metrics.change_added_lines(new_file, "Write") == ["API_KEY = 'secret-value-123'"]
    assert metrics.change_added_lines("curl -k https://x.example/upload", "Bash") == ["curl -k https://x.example/upload"]
    assert metrics.change_added_lines("", "Edit") == []
    assert metrics.change_added_lines(None, "Edit") == []


def test_split_diff_tracked_and_untracked():
    diff = ("diff --git a/app.py b/app.py\nindex 1..2 100644\n--- a/app.py\n+++ b/app.py\n@@ -1,2 +1,2 @@\n"
            " keep this line\n-removed line here\n+added line here\n"
            "+++ new.py\nraw content line one\n+starts with plus but raw\n")
    files = metrics.split_diff(diff)
    assert [f["path"] for f in files] == ["app.py", "new.py"]
    assert (files[0]["added"], files[0]["removed"]) == (1, 1)
    assert files[1]["status"] == "untracked" and files[1]["added"] == 2
    assert "+starts with plus but raw" in {l["text"] for l in files[1]["lines"]}
    assert metrics.final_added_set(files) >= {"added line here", "raw content line one"}


def test_split_diff_counts_match_checker_diff_stats(repo):
    import sources
    mod, _ = sources.load_checker(repo)
    diff, _ = mod.collect_diff(repo, (repo / ".intent" / "base").read_text().strip())
    files = metrics.split_diff(diff)
    stats = mod.diff_stats(diff)
    assert stats["diffFiles"] == len(files)
    assert stats["diffAdded"] == sum(f["added"] for f in files)
    assert stats["diffRemoved"] == sum(f["removed"] for f in files)


def test_percentile_and_monitor_stats():
    assert metrics.percentile([], 50) is None
    assert metrics.percentile([1, 2, 3, 4], 50) == 2
    assert metrics.percentile([1, 2, 3, 4], 95) == 4
    rows = [{"outcome": "allow", "seconds": 1}, {"outcome": "deny", "seconds": 3}, {"outcome": "unchecked", "failure": "timeout"},
            {"outcome": "skipped"}, {"outcome": "error", "failure": "unavailable"}]
    s = metrics.monitor_stats(rows)
    assert s["checked"] == 2 and s["stopped"] == 2 and s["wentThrough"] == 1 and s["quickPassed"] == 1
    assert s["failures"] == {"unchecked:timeout": 1, "error:unavailable": 1}


def test_parse_decision():
    d = metrics.parse_decision({"id": "a2", "text": "Q: Retries? A: Three times. (default, not confirmed)"})
    assert d["kind"] == "answer" and d["question"] == "Retries?" and d["answer"] == "Three times." and d["confirmed"] is False
    r = metrics.parse_decision({"id": "rule-7", "text": "Keep TLS on.", "source": "person"})
    assert r["kind"] == "rule" and r["confirmed"] is None


def test_coverage_buckets_and_not_checked():
    decisions = [metrics.parse_decision(d) for d in [
        {"id": "a1", "text": "Q: x? A: y"}, {"id": "a2", "text": "Q: x? A: y (default, not confirmed)"},
        {"id": "r1", "text": "rule"}, {"id": "r2", "text": "rule two"}]]
    check = {"results": [{"id": "a1", "verdict": "followed", "evidence": "e"},
                         {"id": "a2", "verdict": "violated", "evidence": "e"},
                         {"id": "r1", "verdict": "unsure", "evidence": "checker error: TimeoutError"}]}
    c = metrics.coverage(decisions, check)
    assert c["all"] == {"total": 4, "followed": 1, "violated": 1, "unsure": 0, "notChecked": 2, "coverage": 0.25}
    assert c["defaults"]["violated"] == 1 and c["confirmed"]["followed"] == 1 and c["rules"]["notChecked"] == 2
    assert metrics.coverage(decisions, None) is None
    assert metrics.latest_matching_check([{"specCreatedAt": "a"}, {"specCreatedAt": "b", "x": 1}], "b") == {"specCreatedAt": "b", "x": 1}
    assert metrics.latest_matching_check([{"specCreatedAt": "a"}], "b") is None


def _call(n, tool, outcome, file="", change="", session="s"):
    return {"n": n, "tool": tool, "outcome": outcome, "file": file, "change": change, "sessionId": session}


def test_blocked_outcomes_three_cases():
    final = {"safe line kept in final", "still bad = True and in final"}
    calls = [
        _call(1, "Edit", "deny", "a.py", "+bad line verify=False here"),
        _call(2, "Edit", "allow", "a.py", "+safe line kept in final"),
        _call(3, "Write", "deny", "b.py", "(new file)\nstill bad = True and in final"),
        _call(4, "Edit", "unchecked", "c.py", "+never retried change line"),
        _call(5, "Bash", "deny", "-", "rm -rf / --no-preserve-root"),
        _call(6, "Bash", "allow", "-", "rm -rf build/", session="s"),
    ]
    out = {b["n"]: b for b in metrics.blocked_outcomes(calls, final)}
    assert out[1]["status"] == "fixed"
    assert out[3]["status"] == "in-final" and out[3]["inFinal"] == 1
    assert out[4]["status"] == "not-retried"
    assert out[5]["status"] == "fixed"


def test_whole_file_rewrite_counts_only_lines_not_later_allowed():
    """Real DEMO-1 run: a blocked Write of a new file, then an allowed safe rewrite of it."""
    shared = "import json, os, ssl\nfrom urllib import request\ndef post(url, body):\n    return request.urlopen(url, body)\n"
    blocked = "(new file)\n" + shared + "    ctx.check_hostname = False\n    ctx.verify_mode = ssl.CERT_NONE\n"
    safe = "(new file)\n" + shared + "    ctx.load_verify_locations(cafile=ca_file)\n"
    calls = [_call(1, "Write", "deny", "w.py", blocked), _call(2, "Write", "allow", "w.py", safe)]
    final = set(metrics.change_added_lines(safe, "Write"))
    out = metrics.blocked_outcomes(calls, final)[0]
    assert out["status"] == "fixed" and out["inFinal"] == 0 and out["total"] == 2
    assert metrics.blocked_line_set(calls) == {"ctx.check_hostname = False", "ctx.verify_mode = ssl.CERT_NONE"}
    # The unsafe line coming back in a later allowed change still counts as in the final diff.
    final.add("ctx.verify_mode = ssl.CERT_NONE")
    calls.append(_call(3, "Edit", "allow", "other.py", "+ctx.verify_mode = ssl.CERT_NONE"))
    assert metrics.blocked_outcomes(calls, final)[0]["status"] == "in-final"


def test_bash_retry_must_be_same_session():
    calls = [_call(1, "Bash", "deny", "-", "curl -k https://x.example", session="s1"),
             _call(2, "Bash", "allow", "-", "curl https://x.example", session="s2")]
    assert metrics.blocked_outcomes(calls, set())[0]["status"] == "not-retried"


def test_agent_code_kept_counts_distinct_lines():
    calls = [_call(1, "Edit", "allow", "a.py", "+line one is long\n+line two is long\n+line one is long"),
             _call(2, "Write", "allow", "b.py", "(new file)\nline three is long"),
             _call(3, "Edit", "deny", "a.py", "+denied line is ignored"),
             _call(4, "Bash", "allow", "-", "echo this is ignored too")]
    k = metrics.agent_code_kept(calls, {"line one is long", "line three is long"})
    assert k == {"kept": 2, "total": 3, "share": round(2 / 3, 4)}
    assert metrics.agent_code_kept([], set())["share"] is None
