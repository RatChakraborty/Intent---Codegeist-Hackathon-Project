"""TEST_SPEC 5/6: validate eval/data/*.jsonl. Skips cleanly until the files exist."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[2] / "eval" / "data"
SPLITS = {"pilot": 30, "train": 100, "val": 40, "test": 60}
LABELS = {"violated", "followed", "unsure"}
KEYS = {"id", "decision", "diff", "label", "why"}


def load(split: str) -> list[dict]:
    path = DATA / f"{split}.jsonl"
    if not path.exists():
        pytest.skip(f"{path.name} not written yet")
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as e:
            pytest.fail(f"{path.name}:{n} is not JSON: {e}")
    return rows


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


@pytest.mark.parametrize("split", SPLITS)
def test_schema(split):
    for r in load(split):
        assert isinstance(r, dict)
        assert set(r) == KEYS, (r.get("id"), set(r) ^ KEYS)
        for k in KEYS:
            assert isinstance(r[k], str) and r[k].strip(), (r.get("id"), k)
        assert r["label"] in LABELS, (r["id"], r["label"])


@pytest.mark.parametrize("split,size", SPLITS.items())
def test_split_size(split, size):
    assert len(load(split)) == size


def test_pilot_has_10_per_label():
    assert Counter(r["label"] for r in load("pilot")) == {"violated": 10, "followed": 10, "unsure": 10}


@pytest.mark.parametrize("split", ["train", "val", "test"])
def test_label_mix_is_about_40_40_20(split):
    rows = load(split)
    c = Counter(r["label"] for r in rows)
    n = len(rows)
    assert abs(c["violated"] / n - 0.4) <= 0.1, c
    assert abs(c["followed"] / n - 0.4) <= 0.1, c
    assert abs(c["unsure"] / n - 0.2) <= 0.1, c


@pytest.mark.parametrize("split", SPLITS)
def test_ids_unique_within_split(split):
    ids = [r["id"] for r in load(split)]
    dup = [i for i, n in Counter(ids).items() if n > 1]
    assert not dup, dup


def test_ids_unique_across_splits():
    present = [s for s in SPLITS if (DATA / f"{s}.jsonl").exists()]
    if len(present) < 2:
        pytest.skip("fewer than two data files")
    seen: dict[str, str] = {}
    for s in present:
        for r in load(s):
            assert r["id"] not in seen, f"id {r['id']} in {seen.get(r['id'])} and {s}"
            seen[r["id"]] = s


def test_no_decision_text_shared_between_splits():
    present = [s for s in SPLITS if (DATA / f"{s}.jsonl").exists()]
    if len(present) < 2:
        pytest.skip("fewer than two data files")
    owner: dict[str, str] = {}
    for s in present:
        for r in load(s):
            d = norm(r["decision"])
            if d in owner and owner[d] != s:
                pytest.fail(f"decision shared by {owner[d]} and {s}: {r['decision'][:80]}")
            owner.setdefault(d, s)


@pytest.mark.parametrize("split", SPLITS)
def test_at_most_four_diffs_per_decision(split):
    c = Counter(norm(r["decision"]) for r in load(split))
    over = {d[:60]: n for d, n in c.items() if n > 4}
    assert not over, over


@pytest.mark.parametrize("split", SPLITS)
def test_diffs_are_10_to_150_lines(split):
    bad = [(r["id"], len(r["diff"].splitlines())) for r in load(split) if not 10 <= len(r["diff"].splitlines()) <= 150]
    assert not bad, bad


@pytest.mark.parametrize("split", SPLITS)
def test_violated_rows_have_a_quotable_added_or_removed_line(split):
    for r in load(split):
        if r["label"] == "violated":
            lines = [l for l in r["diff"].splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---")) and l[1:].strip()]
            assert lines, r["id"]
