"""SPEC 6.2 run_check and block_reason."""
from __future__ import annotations

import json
import time

import check

DIFF = "+limit = 11\n+retries = 5\n"
SPEC = {
    "issueKey": "INT-1",
    "createdAt": "2026-12-16T10:00:00.000Z",
    "spec": "# s",
    "decisions": [
        {"id": "a1", "text": "Q: Limit? A: 10", "source": "INT-1"},
        {"id": "a2", "text": "Q: Retries? A: 3", "source": "INT-1"},
        {"id": "r1", "text": "Use UTC.", "source": "INT-0"},
    ],
}


def fake(answers: dict, log: list | None = None, sleep: float = 0.0, raise_for: set = frozenset()):
    def call(prompt, decision, diff, model, url, timeout):
        if log is not None:
            log.append({"decision": decision, "timeout": timeout, "prompt": prompt, "model": model, "url": url, "diff": diff})
        if sleep:
            time.sleep(sleep)
        if decision in raise_for:
            raise ConnectionError("model down")
        v, e = answers.get(decision, ("followed", ""))
        return json.dumps({"verdict": v, "evidence": e})

    return call


def test_one_result_per_decision_in_order():
    log = []
    res = check.run_check(SPEC, DIFF, False, "PROMPT", "m", call=fake({}, log), url="http://x")
    assert [r["id"] for r in res] == ["a1", "a2", "r1"]
    assert [c["decision"] for c in log] == ["Q: Limit? A: 10", "Q: Retries? A: 3", "Use UTC."]
    for r in res:
        assert set(r) == {"id", "verdict", "evidence"}
        assert r["verdict"] in ("followed", "violated", "unsure")
        assert isinstance(r["evidence"], str)


def test_passes_prompt_model_url_and_diff_to_call():
    log = []
    check.run_check(SPEC, DIFF, False, "PROMPT", "qwen", call=fake({}, log), url="http://host:1")
    for c in log:
        assert (c["prompt"], c["model"], c["url"], c["diff"]) == ("PROMPT", "qwen", "http://host:1", DIFF)


def test_verdicts_are_parsed_with_parse_verdict():
    answers = {"Q: Limit? A: 10": ("violated", "limit = 11"), "Q: Retries? A: 3": ("violated", "not in diff")}
    res = check.run_check(SPEC, DIFF, False, "P", "m", call=fake(answers))
    assert res[0] == {"id": "a1", "verdict": "violated", "evidence": "limit = 11"}
    assert res[1]["verdict"] == "unsure"  # evidence not in the diff
    assert res[2]["verdict"] == "followed"


def test_model_error_gives_unsure_with_checker_error_and_continues():
    res = check.run_check(SPEC, DIFF, False, "P", "m", call=fake({}, raise_for={"Q: Retries? A: 3"}))
    assert [r["id"] for r in res] == ["a1", "a2", "r1"]
    assert res[1]["verdict"] == "unsure"
    assert res[1]["evidence"].startswith("checker error:")
    assert res[0]["verdict"] == "followed" and res[2]["verdict"] == "followed"


def test_time_budget_marks_remaining_decisions():
    log = []
    res = check.run_check(SPEC, DIFF, False, "P", "m", call=fake({}, log, sleep=0.3), budget_seconds=0.4)
    assert len(res) == 3
    assert res[-1] == {"id": "r1", "verdict": "unsure", "evidence": "checker error: time budget"}
    assert len(log) < 3


def test_zero_budget_calls_nothing():
    log = []
    res = check.run_check(SPEC, DIFF, False, "P", "m", call=fake({}, log), budget_seconds=0)
    assert log == []
    assert all(r == {"id": d["id"], "verdict": "unsure", "evidence": "checker error: time budget"} for r, d in zip(res, SPEC["decisions"]))


def test_per_call_timeout_never_exceeds_remaining_budget():
    log = []
    check.run_check(SPEC, DIFF, False, "P", "m", call=fake({}, log, sleep=0.1), budget_seconds=0.5)
    assert log
    assert log[0]["timeout"] <= 0.5
    for i, c in enumerate(log):
        assert 0 < c["timeout"] <= 0.5 - 0.1 * i + 0.05


def test_incomplete_downgrades_followed_but_not_violated():
    answers = {"Q: Limit? A: 10": ("violated", "limit = 11"), "Q: Retries? A: 3": ("followed", "retries = 5")}
    res = check.run_check(SPEC, DIFF, True, "P", "m", call=fake(answers))
    assert res[0]["verdict"] == "violated"
    assert res[1]["verdict"] == "unsure"
    assert res[2]["verdict"] == "unsure"


def test_complete_keeps_followed():
    res = check.run_check(SPEC, DIFF, False, "P", "m", call=fake({}))
    assert all(r["verdict"] == "followed" for r in res)


# ---------------------------------------------------------------- block_reason
def test_block_reason_none_without_violations():
    res = [{"id": "a1", "verdict": "followed", "evidence": ""}, {"id": "a2", "verdict": "unsure", "evidence": "checker error: x"}]
    assert check.block_reason(SPEC, res) is None


def test_block_reason_none_for_empty_results():
    assert check.block_reason(SPEC, []) is None


def test_block_reason_one_violation():
    res = [
        {"id": "a1", "verdict": "violated", "evidence": "limit = 11"},
        {"id": "a2", "verdict": "followed", "evidence": ""},
    ]
    msg = check.block_reason(SPEC, res)
    assert isinstance(msg, str)
    assert "Q: Limit? A: 10" in msg
    assert "limit = 11" in msg
    assert "Q: Retries? A: 3" not in msg
    low = msg.lower()
    assert "fix" in low and "explain" in low


def test_block_reason_several_violations():
    res = [
        {"id": "a1", "verdict": "violated", "evidence": "limit = 11"},
        {"id": "a2", "verdict": "violated", "evidence": "retries = 5"},
        {"id": "r1", "verdict": "followed", "evidence": ""},
    ]
    msg = check.block_reason(SPEC, res)
    for s in ("Q: Limit? A: 10", "limit = 11", "Q: Retries? A: 3", "retries = 5"):
        assert s in msg
    assert "Use UTC." not in msg
