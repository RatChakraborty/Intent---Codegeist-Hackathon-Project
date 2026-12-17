"""SPEC 6.2 parse_verdict."""
from __future__ import annotations

import json

import check
import pytest

DIFF = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,3 +1,4 @@
 def handler():
-    timeout = 30
+    timeout   =   300
+    retries = 5
     return run(timeout)
"""


def raw(verdict, evidence=None):
    o = {"verdict": verdict}
    if evidence is not None:
        o["evidence"] = evidence
    return json.dumps(o)


@pytest.mark.parametrize("v", ["followed", "unsure"])
def test_followed_and_unsure_pass_through(v):
    out = check.parse_verdict(raw(v, "some evidence"), DIFF)
    assert out["verdict"] == v
    assert out["evidence"] == "some evidence"


def test_violated_with_evidence_in_diff_stands():
    out = check.parse_verdict(raw("violated", "retries = 5"), DIFF)
    assert out == {"verdict": "violated", "evidence": "retries = 5"}


def test_returns_only_verdict_and_evidence():
    out = check.parse_verdict(raw("followed", "x"), DIFF)
    assert set(out) == {"verdict", "evidence"}


def test_surrounding_prose_is_ignored():
    text = 'Sure! Here is my answer:\n{"verdict": "violated", "evidence": "retries = 5"}\nHope that helps.'
    assert check.parse_verdict(text, DIFF)["verdict"] == "violated"


def test_code_fence_around_json_is_ignored():
    text = '```json\n{"verdict": "followed", "evidence": "x"}\n```'
    assert check.parse_verdict(text, DIFF)["verdict"] == "followed"


def test_nested_braces_inside_evidence_survive_extraction():
    d = DIFF + "+    cfg = {\"a\": {\"b\": 1}}\n"
    text = 'Answer: {"verdict": "violated", "evidence": "cfg = {\\"a\\": {\\"b\\": 1}}"} done'
    out = check.parse_verdict(text, d)
    assert out["verdict"] == "violated"


@pytest.mark.parametrize("text", ["not json at all", "{verdict: violated}", '{"verdict": "violated", "evidence": "retries = 5"', "", "   ", "[]", '["violated"]', "null"])
def test_invalid_or_empty_output_is_unsure(text):
    assert check.parse_verdict(text, DIFF)["verdict"] == "unsure"


@pytest.mark.parametrize("v", ["pass", "fail", "", None, 1, "ok"])
def test_unknown_verdict_is_unsure(v):
    assert check.parse_verdict(json.dumps({"verdict": v, "evidence": "retries = 5"}), DIFF)["verdict"] == "unsure"


@pytest.mark.parametrize("v", ["VIOLATED", "Followed", "followed "])
def test_AMBIGUOUS_verdict_in_other_case_or_with_spaces_is_unknown_so_unsure(v):
    assert check.parse_verdict(json.dumps({"verdict": v, "evidence": "retries = 5"}), DIFF)["verdict"] == "unsure"


def test_violated_with_evidence_absent_from_diff_is_unsure():
    assert check.parse_verdict(raw("violated", "retries = 99"), DIFF)["verdict"] == "unsure"


@pytest.mark.parametrize("ev", ["", "   ", None])
def test_violated_with_empty_or_absent_evidence_is_unsure(ev):
    assert check.parse_verdict(raw("violated", ev), DIFF)["verdict"] == "unsure"


def test_violated_evidence_with_non_string_type_is_unsure():
    assert check.parse_verdict(json.dumps({"verdict": "violated", "evidence": 5}), DIFF)["verdict"] == "unsure"


@pytest.mark.parametrize(
    "ev",
    [
        "+    retries = 5",  # with the diff marker
        "+retries = 5",
        "retries   =    5",  # whitespace differs
        "timeout = 300",  # diff has extra inner spaces
        "-    timeout = 30",  # a removed line
        "timeout = 30",
        "  return run(timeout)",  # context line, leading space marker
    ],
)
def test_evidence_differing_only_by_markers_or_whitespace_stands(ev):
    assert check.parse_verdict(raw("violated", ev), DIFF)["verdict"] == "violated"


def test_evidence_spanning_two_lines_stands():
    ev = "+    timeout = 300\n+    retries = 5"
    assert check.parse_verdict(raw("violated", ev), DIFF)["verdict"] == "violated"


def test_evidence_is_cut_to_500_characters():
    long = "e" * 900
    out = check.parse_verdict(raw("followed", long), DIFF)
    assert out["evidence"] == long[:500]


def test_violated_long_evidence_in_diff_is_cut_to_500():
    line = "q" * 700
    d = DIFF + "+" + line + "\n"
    out = check.parse_verdict(raw("violated", line), d)
    assert out["verdict"] == "violated"
    assert len(out["evidence"]) == 500


def test_missing_evidence_for_followed_is_a_string():
    out = check.parse_verdict(raw("followed"), DIFF)
    assert out["verdict"] == "followed"
    assert isinstance(out["evidence"], str)
