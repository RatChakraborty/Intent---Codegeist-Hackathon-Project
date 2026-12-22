import metrics


def test_normalize_and_keep_line():
    assert metrics.normalize("  a   b\t c ") == "a b c"
    assert not metrics.keep_line("x = 1")          # shorter than 8
    assert not metrics.keep_line("})];;,,")         # punctuation only
    assert not metrics.keep_line("import json")     # boilerplate shared by a block and its fix
    assert not metrics.keep_line("return r.status")
    assert metrics.keep_line("ctx.verify_mode = ssl.CERT_NONE")
    assert metrics.keep_line("return_value = compute(x)")


def test_monitor_stats():
    rows = [{"outcome": "allow", "seconds": 1}, {"outcome": "allow", "seconds": 3}, {"outcome": "deny", "seconds": 2},
            {"outcome": "unchecked", "seconds": 10}, {"outcome": "skipped"}, {"outcome": "weird"}]
    s = metrics.monitor_stats(rows)
    assert s["counts"]["allow"] == 2 and s["checked"] == 3 and s["stopped"] == 2
    assert s["wentThrough"] == 2 and s["quickPassed"] == 1 and s["total"] == 6
    assert s["p50"] == 2.5 and s["slowest"][0]["seconds"] == 10


def test_percentile_empty():
    assert metrics.percentile([], 0.5) is None


def test_parse_decisions():
    ds = metrics.parse_decisions({"decisions": [
        {"id": "a1", "text": "Q: Who? A: Admins only."},
        {"id": "a2", "text": "Q: TLS? A: On. (default, not confirmed)"},
        {"id": "r1", "text": "Paginate at 50."}]})
    assert ds[0]["kind"] == "answer" and ds[0]["confirmed"] and ds[0]["answer"] == "Admins only."
    assert ds[1]["confirmed"] is False and ds[1]["answer"] == "On."
    assert ds[2]["kind"] == "rule"
    assert metrics.parse_decisions(None) == []


def test_coverage_not_checked_is_not_zero():
    ds = metrics.parse_decisions({"decisions": [{"id": "a1", "text": "Q: x? A: y"}]})
    assert metrics.coverage(ds, None)["checked"] is False


def test_coverage_buckets():
    spec = {"createdAt": "T1", "decisions": [
        {"id": "a1", "text": "Q: a? A: b"}, {"id": "a2", "text": "Q: c? A: d (default, not confirmed)"},
        {"id": "r1", "text": "rule"}, {"id": "r2", "text": "rule two"}]}
    checks = [{"specCreatedAt": "T0", "results": []},
              {"specCreatedAt": "T1", "results": [{"id": "a1", "verdict": "followed", "evidence": "x"},
                                                  {"id": "a2", "verdict": "violated", "evidence": "y"},
                                                  {"id": "r1", "verdict": "unsure", "evidence": "checker error: t"}]}]
    latest = metrics.latest_matching_check(checks, spec)
    cov = metrics.coverage(metrics.parse_decisions(spec), latest)
    assert cov["all"] == {"total": 4, "followed": 1, "violated": 1, "unsure": 0, "notChecked": 2, "coverage": 0.25}
    assert cov["confirmed"]["followed"] == 1 and cov["defaults"]["violated"] == 1
    assert cov["rules"]["notChecked"] == 2


def test_split_diff_tracked_and_untracked():
    diff = "\n".join([
        "diff --git a/x.py b/x.py", "--- a/x.py", "+++ b/x.py", "@@ -1 +1,2 @@", " keep", "-old line", "+new line here",
        "+++ new.py", "first raw line", "second raw line"])
    files = metrics.split_diff(diff)
    assert [f["file"] for f in files] == ["x.py", "new.py"]
    assert files[0]["added"] == 1 and files[0]["removed"] == 1
    assert files[1]["untracked"] and files[1]["added"] == 2 and files[1]["addedLines"][0] == "first raw line"


def test_change_added_lines_formats():
    assert metrics.change_added_lines({"tool": "Bash", "change": "rm -rf /"}) == ["rm -rf /"]
    assert metrics.change_added_lines({"tool": "Write", "change": "(new file)\na\nb"}) == ["a", "b"]
    assert metrics.change_added_lines({"tool": "Edit", "change": "--- a/x\n+++ b/x\n@@\n ctx\n+added\n-gone"}) == ["added"]


def test_blocked_outcomes_three_states():
    final = metrics.final_added_set([{"addedLines": ["secret_token = 'abc123456'", "safe_value = os.environ['K']"]}])
    rows = [
        {"_n": 0, "tool": "Write", "file": "a.py", "outcome": "deny", "change": "(new file)\nverify_mode = CERT_NONE_x"},
        {"_n": 1, "tool": "Write", "file": "a.py", "outcome": "allow", "change": "(new file)\nsafe_value = os.environ['K']"},
        {"_n": 2, "tool": "Write", "file": "b.py", "outcome": "deny", "change": "(new file)\nsecret_token = 'abc123456'"},
        {"_n": 3, "tool": "Edit", "file": "c.py", "outcome": "unchecked", "change": "+never_retried_line()"},
    ]
    out = {b["n"]: b["status"] for b in metrics.blocked_outcomes(rows, final)}
    assert out == {0: "fixed", 2: "in-final", 3: "not-retried"}


def test_agent_code_kept():
    final = metrics.final_added_set([{"addedLines": ["kept_line_one = 1", "kept_line_two = 2"]}])
    rows = [{"tool": "Write", "outcome": "allow", "change": "(new file)\nkept_line_one = 1\nrewritten_away = 3"},
            {"tool": "Edit", "outcome": "allow", "change": "+kept_line_two = 2"},
            {"tool": "Bash", "outcome": "allow", "change": "echo not_counted_here"},
            {"tool": "Write", "outcome": "deny", "change": "(new file)\nblocked_not_counted = 1"}]
    assert metrics.agent_code_kept(rows, final) == {"kept": 2, "total": 3, "share": round(2 / 3, 4)}
