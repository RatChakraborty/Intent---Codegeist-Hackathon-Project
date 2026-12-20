#!/usr/bin/env python3
"""Builds the Checker (M3) rows: training/data/m3/{train,val,test}.jsonl (TRAINING_SPEC 4, M3).

Row format is eval/data's {id, decision, diff, label, why} plus the common fields and `line`,
the gold line number in checker/check.py `number_diff` numbering (line mode answers
{line, verdict}).

Sources: eval/data/train.jsonl (split train) and val.jsonl (split val, model selection only),
hand-written families, CyberNative v2 and CVEfixes. Families and datasets are split by
repository, so val/test hold families the model never trained on.

    python3 training/pipelines/build_m3.py --exclude benchmarks/EXCLUDE.jsonl
    python3 training/pipelines/build_m3.py --draft
"""
from __future__ import annotations

import argparse
import collections
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from categories import TEXT  # noqa: E402
from common import (DATA, EXCLUDE_DEFAULT, Exclusion, checker, code_hash, read_jsonl, repo_split, rng,  # noqa: E402
                    write_jsonl)
from render import git_diff  # noqa: E402
from src_templates import code_cases  # noqa: E402

UNSURE_SHARE = 0.2


def gold(diff: str, key: str | None, signs: str = "+") -> int:
    """Number of the first line with marker in `signs` that contains `key` (0 when key is None)."""
    if key is None:
        return 0
    _, lines = checker().number_diff(diff)
    for n, text in lines.items():
        if text[:1] in signs and key in text[1:]:
            return n
    raise ValueError(f"key not found: {key!r}")


def row(src: dict, rid: str, decision: str, diff: str, label: str, line: int, why: str, kind: str) -> dict:
    return {"id": rid, "source": src["source"], "repo": src["repo"], "license": src["license"],
            "labeler": src["labeler"], "split": None, "decision": decision, "diff": diff, "label": label,
            "why": why, "line": line, "kind": kind, "codes": [diff], "cves": src.get("cves", []),
            "records": src.get("records", []), "group": src.get("group", src["repo"])}


def from_eval() -> list[dict]:
    out = []
    for split in ("train", "val"):
        for x in read_jsonl(DATA / "interim" / f"m3_eval_{split}.jsonl"):
            x = dict(x)
            x.pop("line_how", None)
            x["group"] = "eval-data-" + split
            x.setdefault("cves", [])
            x.setdefault("records", [])
            out.append(x)
    return out


def from_templates(r) -> list[dict]:
    cases = code_cases()
    out = []
    for c in cases:
        src = {"source": c["source"], "repo": c["repo"], "license": c["license"], "labeler": c["labeler"]}
        d_ok = git_diff(c["path"], c["before"], c["after_fixed"])
        d_bad = git_diff(c["path"], c["before"], c["after_vuln"])
        out.append(row(src, f"m3-{c['id']}-followed", c["decision"], d_ok, "followed", gold(d_ok, c["fixed_key"]),
                       "The fix line implements the decision.", "template-followed"))
        out.append(row(src, f"m3-{c['id']}-violated", c["decision"], d_bad, "violated", gold(d_bad, c["vuln_key"]),
                       c["reason"], "template-violated"))
    # unsure: a decision about one weakness checked against a change about another (different category)
    by_cat = collections.defaultdict(list)
    for c in cases:
        by_cat[c["category"]].append(c)
    for c in cases:
        if r.random() > 0.5:
            continue
        other_cats = [k for k in by_cat if k != c["category"]]
        o = r.choice(by_cat[r.choice(other_cats)])
        d = git_diff(o["path"], o["before"], o["after_fixed"])
        src = {"source": c["source"], "repo": c["repo"], "license": c["license"], "labeler": c["labeler"]}
        out.append(row(src, f"m3-{c['id']}-unsure-{o['id']}", c["decision"], d, "unsure", 0,
                       "No line in the changes is about this decision.", "template-unsure"))
    return out


def _first_new_line(a: str, b: str) -> str | None:
    """The first non-blank line of `a` that does not appear in `b`."""
    other = {l.strip() for l in b.splitlines()}
    for line in a.splitlines():
        t = line.strip()
        is_import = t.startswith(("import ", "from ")) or ("require(" in t and t.startswith(("const ", "let ", "var ")))
        if not t or t in other or is_import:
            continue
        return t
    return None


def from_cybernative() -> list[dict]:
    path = DATA / "interim" / "cybernative_v2.jsonl"
    if not path.exists():
        return []
    out = []
    for c in read_jsonl(path):
        src = {"source": c["source"], "repo": c["repo"], "license": c["license"],
               "labeler": "dataset:executed-attack-harness+rule:pair-diff-line",
               "records": [["CyberNative/Code_Vulnerability_Security_DPO_v2", c["record"]]]}
        decision = TEXT[c["category"]][2]
        kv, kf = _first_new_line(c["vuln"], c["fixed"]), _first_new_line(c["fixed"], c["vuln"])
        if not kv or not kf:
            continue
        d_bad, d_ok = git_diff(c["path"], None, c["vuln"]), git_diff(c["path"], None, c["fixed"])
        try:
            out.append(row(src, f"m3-{c['id']}-violated", decision, d_bad, "violated", gold(d_bad, kv),
                           f"{c['cwe']}: {c['cwe_name']}", "cybernative-violated"))
            out.append(row(src, f"m3-{c['id']}-followed", decision, d_ok, "followed", gold(d_ok, kf),
                           "The fixed version handles the weakness.", "cybernative-followed"))
        except ValueError:
            continue
    return out


def _reverse(diff: str) -> str:
    """Swaps + and - in a one-file diff (the change that puts the vulnerable code back)."""
    out = []
    for line in diff.splitlines():
        if line.startswith("+++ ") or line.startswith("--- "):
            out.append(line)
        elif line.startswith("@@"):
            import re
            m = re.match(r"@@ -(\d+(?:,\d+)?) \+(\d+(?:,\d+)?) @@(.*)", line)
            out.append(f"@@ -{m.group(2)} +{m.group(1)} @@{m.group(3)}" if m else line)
        elif line.startswith("+"):
            out.append("-" + line[1:])
        elif line.startswith("-"):
            out.append("+" + line[1:])
        else:
            out.append(line)
    return "\n".join(out) + "\n"


def from_cvefixes() -> list[dict]:
    path = DATA / "interim" / "cvefixes.jsonl"
    if not path.exists():
        return []
    out = []
    for i, c in enumerate(read_jsonl(path)):
        src = {"source": "huggingface:hitoshura25/cvefixes (CVEfixes v1.0.8)", "repo": c["repo"],
               "license": "CC-BY-4.0", "labeler": "rule:cvefixes-signature", "cves": [c["cve"]]}
        decision = TEXT[c["category"]][2]
        sig = c["signature_line"].strip()
        fwd, rev = c["diff"], _reverse(c["diff"])
        try:
            if c["signature_side"] == "vuln":
                # followed: the + line most like the vulnerable line it replaced
                plus = [l[1:] for l in fwd.splitlines() if l.startswith("+") and not l.startswith("+++")]
                best = max(plus, key=lambda p: difflib.SequenceMatcher(None, p.strip(), sig).ratio()).strip()
                ok_line, bad_line = gold(fwd, best, "+"), gold(rev, sig, "+")
            else:
                ok_line, bad_line = gold(fwd, sig, "+"), gold(rev, sig, "-")
        except ValueError:
            continue
        out.append(row(src, f"m3-cve-{i}-followed", decision, fwd, "followed", ok_line,
                       f"{c['cve']} fix ({c['cwe']}).", "cvefixes-followed"))
        out.append(row(src, f"m3-cve-{i}-violated", decision, rev, "violated", bad_line,
                       f"Reverts the {c['cve']} fix ({c['cwe']}).", "cvefixes-violated"))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exclude", default=str(EXCLUDE_DEFAULT))
    ap.add_argument("--draft", action="store_true")
    args = ap.parse_args(argv)
    excl = Exclusion(Path(args.exclude))
    if not excl.present and not args.draft:
        print(f"{args.exclude} not found. TRAINING_SPEC 2.1: splits are not finalized without it. "
              "Use --draft to build a draft set.", file=sys.stderr)
        return 2
    r = rng("m3")
    rows = from_eval() + from_templates(r) + from_cybernative() + from_cvefixes()
    dropped = collections.Counter()
    if excl.present:
        kept = []
        for x in rows:
            why = excl.reason(x)
            if why:
                dropped[why] += 1
            else:
                kept.append(x)
        rows = kept
    for x in rows:
        if x["split"] is None:
            x["split"] = repo_split(x["group"])
    # de-duplicate: identical (decision, diff) once; val/test rows whose diff is in train are dropped
    seen, out = set(), []
    train_hashes = set()
    for x in sorted(rows, key=lambda z: {"train": 0, "val": 1, "test": 2}[z["split"]]):
        key = (x["decision"], code_hash(x["diff"]), x["label"])
        if key in seen:
            continue
        if x["split"] != "train" and code_hash(x["diff"]) in train_hashes and not x["group"].startswith("eval-data"):
            continue
        seen.add(key)
        if x["split"] == "train":
            train_hashes.add(code_hash(x["diff"]))
        out.append(x)
    rows = out
    chk = checker()
    for x in rows:  # every gold line must be valid for its label under parse_line_verdict
        _, lines = chk.number_diff(x["diff"])
        t = lines.get(x["line"], "")
        assert x["label"] != "violated" or t[:1] in "+-", x["id"]
        assert x["label"] != "followed" or t, x["id"]
    out_dir = DATA / ("draft/m3" if args.draft or not excl.present else "m3")
    stats = {"exclusion_file": args.exclude if excl.present else None, "exclusion_sha256": excl.sha256_of_file(),
             "dropped_by_exclusion": dict(dropped)}
    for split in ("train", "val", "test"):
        part = sorted([x for x in rows if x["split"] == split], key=lambda z: z["id"])
        write_jsonl(out_dir / f"{split}.jsonl", part)
        stats[split] = {"rows": len(part), "by_label": dict(collections.Counter(x["label"] for x in part)),
                        "by_kind": dict(collections.Counter(x["kind"] for x in part))}
    (out_dir / "stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps({s: stats[s] for s in ("train", "val", "test")}, indent=1), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
