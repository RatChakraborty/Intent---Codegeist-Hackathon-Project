"""SPEC 7 eval/score.py."""
from __future__ import annotations

import math

import pytest
import score as sc

V, F, U = "violated", "followed", "unsure"
WHY = "The diff sets the limit to 11 instead of 10."


@pytest.mark.parametrize("v", [V, F, U])
def test_equal_verdicts_score_1(v):
    s, _ = sc.score(v, v, WHY)
    assert s == 1.0


@pytest.mark.parametrize("expected", [V, F])
def test_predicting_unsure_otherwise_scores_0_3(expected):
    s, fb = sc.score(U, expected, WHY)
    assert s == pytest.approx(0.3)
    assert WHY in fb


@pytest.mark.parametrize("pred,exp", [(F, V), (V, F), (V, U), (F, U)])
def test_other_mismatches_score_0(pred, exp):
    s, fb = sc.score(pred, exp, WHY)
    assert s == 0.0
    assert WHY in fb


def test_missed_violation_feedback():
    s, fb = sc.score(F, V, WHY)
    assert s == 0.0
    assert fb.startswith("Missed a violation")
    assert WHY in fb


@pytest.mark.parametrize("pred,exp", [(V, F), (V, U), (F, U), (U, V), (U, F)])
def test_only_missed_violation_says_missed_a_violation(pred, exp):
    _, fb = sc.score(pred, exp, WHY)
    assert not fb.startswith("Missed a violation")


def test_score_returns_float_and_str():
    for p in (V, F, U):
        for e in (V, F, U):
            s, fb = sc.score(p, e, WHY)
            assert isinstance(s, float) and isinstance(fb, str)


def row(e, p, s):
    return {"expected": e, "predicted": p, "seconds": s}


def test_metrics_hand_computed():
    rows = [
        row(V, V, 1.0),
        row(V, F, 2.0),
        row(V, U, 3.0),
        row(F, F, 4.0),
        row(F, V, 5.0),
        row(U, U, 6.0),
        row(U, F, 7.0),
    ]
    m = sc.metrics(rows)
    assert m["n"] == 7
    assert m["accuracy"] == pytest.approx(3 / 7)
    assert m["violations_caught"] == pytest.approx(1 / 3)
    assert m["violations_missed"] == pytest.approx(1 / 3)
    assert m["false_flags"] == pytest.approx(1 / 2)
    assert m["unsure_share"] == pytest.approx(2 / 7)
    assert m["median_seconds"] == pytest.approx(4.0)


def test_metrics_even_count_median():
    m = sc.metrics([row(F, F, 1.0), row(F, F, 2.0), row(F, F, 10.0), row(F, F, 4.0)])
    assert m["median_seconds"] == pytest.approx(3.0)
    assert m["accuracy"] == 1.0


def test_metrics_zero_denominators_are_none():
    m = sc.metrics([row(U, U, 1.0), row(U, F, 2.0)])
    assert m["violations_caught"] is None
    assert m["violations_missed"] is None
    assert m["false_flags"] is None
    assert m["accuracy"] == pytest.approx(0.5)


def test_metrics_empty_rows():
    m = sc.metrics([])
    assert m["n"] == 0
    for k in ("accuracy", "violations_caught", "violations_missed", "false_flags", "unsure_share"):
        assert m[k] is None, k


def test_metrics_keys():
    m = sc.metrics([row(V, V, 1.0)])
    assert set(m) >= {"n", "accuracy", "violations_caught", "violations_missed", "false_flags", "unsure_share", "median_seconds"}
    assert not any(isinstance(v, float) and math.isnan(v) for v in m.values())
