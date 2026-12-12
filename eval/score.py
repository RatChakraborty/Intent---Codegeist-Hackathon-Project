"""Scoring for the Intent checker evaluation."""
from __future__ import annotations

import statistics


def score(predicted: str, expected: str, why: str) -> tuple[float, str]:
    if predicted == expected:
        return 1.0, f"Correct: {expected}."
    if predicted == "unsure":
        return 0.3, f"Answered unsure, but the answer is {expected}. {why}".strip()
    if expected == "violated" and predicted == "followed":
        return 0.0, f"Missed a violation: answered followed, but the changes break the decision. {why}".strip()
    return 0.0, f"Answered {predicted}, but the answer is {expected}. {why}".strip()


def _ratio(num: int, den: int):
    return None if den == 0 else num / den


def metrics(rows: list[dict]) -> dict:
    n = len(rows)
    exp_violated = [r for r in rows if r["expected"] == "violated"]
    exp_followed = [r for r in rows if r["expected"] == "followed"]
    seconds = [r["seconds"] for r in rows if r.get("seconds") is not None]
    return {
        "n": n,
        "accuracy": _ratio(sum(r["predicted"] == r["expected"] for r in rows), n),
        "violations_caught": _ratio(sum(r["predicted"] == "violated" for r in exp_violated), len(exp_violated)),
        "violations_missed": _ratio(sum(r["predicted"] == "followed" for r in exp_violated), len(exp_violated)),
        "false_flags": _ratio(sum(r["predicted"] == "violated" for r in exp_followed), len(exp_followed)),
        "unsure_share": _ratio(sum(r["predicted"] == "unsure" for r in rows), n),
        "median_seconds": statistics.median(seconds) if seconds else None,
    }
