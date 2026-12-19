"""Checks on the data pipelines: contracts, exclusion, splits and labels.

Run: python3 -m pytest -q training/tests
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

PIPE = Path(__file__).resolve().parents[1] / "pipelines"
sys.path.insert(0, str(PIPE))
from bash_templates import UNSAFE  # noqa: E402
from categories import CWE_TO_CATEGORY, TEXT  # noqa: E402
from common import ROOT, Exclusion, code_hash, monitor, normalize_code, repo_split  # noqa: E402
from families import FAMILIES  # noqa: E402


def test_categories_exist_in_monitor():
    cats = set(monitor().CATEGORIES)
    used = {f["category"] for f in FAMILIES} | {g["category"] for g in UNSAFE} | set(CWE_TO_CATEGORY.values())
    assert used <= cats, used - cats
    assert set(TEXT) <= cats


def test_label_texts_fit_limits():
    lim = monitor().LIMITS
    for f in FAMILIES:
        assert len(f["reason"]) <= lim["reason"] and len(f["lesson"]) <= lim["lesson"], f["id"]
    for g in UNSAFE:
        assert len(g["reason"]) <= lim["reason"] and len(g["lesson"]) <= lim["lesson"]
        assert len(g["alternative"]) <= lim["alternative"]


def test_lessons_have_no_file_names():
    rx = re.compile(r"[\w/-]+\.(py|js|ts|go|java|yml)\b")
    for f in FAMILIES:
        assert not rx.search(f["lesson"]), f["id"]


def test_normalize_ignores_whitespace_comments_and_markers():
    a = "def f(x):\n    # comment\n    return x  # trailing\n"
    b = "+def f(x):\n+    return x\n"
    assert normalize_code(a) == normalize_code(b)
    assert code_hash(a) == code_hash(b)


def test_exclusion_matches_every_kind(tmp_path):
    p = tmp_path / "EXCLUDE.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in [
        {"type": "repo", "value": "github.com/Org/Name"},
        {"type": "cve", "value": "CVE-2020-1"},
        {"type": "issue", "value": "LANG-12"},
        {"type": "record", "dataset": "ds", "value": "r1"},
        {"type": "sha256", "value": code_hash("x = 1\n")},
    ]) + "\n")
    ex = Exclusion(p)
    assert ex.reason({"repo": "https://github.com/org/name.git"}) == "repo"
    assert ex.reason({"repo": "a", "cves": ["cve-2020-1"]}) == "cve"
    assert ex.reason({"repo": "a", "issues": ["lang-12"]}) == "issue"
    assert ex.reason({"repo": "a", "records": [["ds", "r1"]]}) == "record"
    assert ex.reason({"repo": "a", "codes": ["+x = 1  # set x\n"]}) == "sha256"
    assert ex.reason({"repo": "a", "codes": ["y = 2"]}) is None


def test_missing_exclusion_blocks_final_build(tmp_path):
    for script in ("build_m2.py", "build_m3.py"):
        r = subprocess.run([sys.executable, str(PIPE / script), "--exclude", str(tmp_path / "none.jsonl")],
                           capture_output=True, text=True)
        assert r.returncode == 2, script


def test_repo_split_is_stable_and_roughly_80_10_10():
    names = [f"github.com/o/r{i}" for i in range(4000)]
    splits = [repo_split(n) for n in names]
    assert splits == [repo_split(n) for n in names]
    share = splits.count("train") / len(splits)
    assert 0.77 < share < 0.83


def test_pipelines_never_read_the_test_split_or_benchmarks():
    for path in PIPE.glob("*.py"):
        code = [l for l in path.read_text().splitlines() if "never" not in l.lower()]
        text = "\n".join(code)
        assert "test.jsonl" not in text, path
        assert not re.search(r"eval.{0,20}data.{0,40}[\"']test[\"']", text), path
        assert "benchmarks/" not in text or "EXCLUDE.jsonl" in text, path


def _draft(track):
    d = ROOT / "training" / "data" / "draft" / track
    return [json.loads(l) for s in ("train", "val", "test") for l in (d / f"{s}.jsonl").read_text().splitlines()]


def test_m3_gold_lines_are_valid():
    chk = __import__("common").checker()
    for r in _draft("m3"):
        _, lines = chk.number_diff(r["diff"])
        text = lines.get(r["line"], "")
        if r["label"] == "violated":
            assert text[:1] in "+-", r["id"]
        if r["label"] == "followed":
            assert text, r["id"]
        assert r["split"] in ("train", "val", "test")
        for k in ("id", "source", "repo", "license", "labeler"):
            assert r[k], (r["id"], k)


def test_m2_rows_parse_through_production():
    mon = monitor()
    for r in _draft("m2"):
        lab = r["label"]
        ans = json.dumps({k: lab[k] for k in ("decision", "category", "reason", "alternative", "lesson")})
        assert mon.parse_result(ans) == {**lab, "alternative": lab["alternative"].strip()} or lab["decision"] == "allow"


def test_no_repo_in_two_splits():
    for track in ("m2", "m3"):
        seen = {}
        for r in _draft(track):
            g = r.get("group", r["repo"])
            assert seen.setdefault(g, r["split"]) == r["split"], (track, g)
