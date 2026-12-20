#!/usr/bin/env python3
"""Build the varied M3 training set: fewer near-copies, more substantively different rows.

    python3 distill/pipelines/build_varied.py [--per-parent 1]

train = gold chat rows (distill/data/m3/chat/train.jsonl, eval-data rows already 3x)
      + at most --per-parent renamed "variant" rows per gold row (aug.jsonl had about 3.7 each)
      + every kept cross and lookalike row from aug.jsonl
      + every labelled row from aug_varied.jsonl (unsafe, logic, cross; varied_m3.py)
val   = distill/data/m3/chat/val.jsonl unchanged.
Writes distill/data/m3/chat-varied/{train,val}.jsonl and distill/data/m3/stats_varied.json.
"""
from __future__ import annotations

import argparse
import collections
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import read_jsonl, write_jsonl  # noqa: E402
from format import chat_messages_m3  # noqa: E402

D = HERE.parent / "data" / "m3"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-parent", type=int, default=1)
    ap.add_argument("--seed", type=int, default=20261221)
    args = ap.parse_args(argv)
    rng = random.Random(args.seed)

    gold = read_jsonl(D / "chat" / "train.jsonl")
    aug = [r for r in read_jsonl(D / "aug.jsonl") if "label" in r and not r.get("dropped")]
    varied = [r for r in read_jsonl(D / "aug_varied.jsonl") if "label" in r and not r.get("dropped")]
    # A logic edit flips the line that implements the decision. The teacher still called 163 of 213
    # "followed": that is its own blind spot (it catches 81% of violations), and training on those
    # labels would teach the student to miss violations. Keep only the logic edits it called violated.
    n_before = len(varied)
    varied = [r for r in varied if not (r["kind"] == "logic" and r["label"]["verdict"] == "followed")]
    dropped_logic_followed = n_before - len(varied)

    by_parent = collections.defaultdict(list)
    extra = []
    for r in aug:
        (by_parent[r["parent"]] if r["kind"] == "variant" else extra).append(r)
    variants = []
    for parent in sorted(by_parent):
        rows = by_parent[parent]
        rng.shuffle(rows)
        variants.extend(rows[: args.per_parent])

    out, labels, sources = list(gold), collections.Counter(), collections.Counter()
    for r in gold:
        labels[json.loads(r["messages"][2]["content"])["verdict"]] += 1
        sources["gold"] += 1
    for r in variants + extra + varied:
        row = {"decision": r["decision"], "diff": r["diff"], "line": r["label"]["line"], "label": r["label"]["verdict"]}
        out.append({"id": r["cid"], "messages": chat_messages_m3(row)})
        labels[row["label"]] += 1
        sources[r["source"]] += 1
    rng.shuffle(out)
    write_jsonl(D / "chat-varied" / "train.jsonl", out)
    write_jsonl(D / "chat-varied" / "val.jsonl", read_jsonl(D / "chat" / "val.jsonl"))
    stats = {"train": len(out), "labels": labels, "by_source": sources,
             "variants_before_cap": sum(len(v) for v in by_parent.values()), "variant_parents": len(by_parent),
             "per_parent": args.per_parent, "dropped_logic_followed": dropped_logic_followed}
    (D / "stats_varied.json").write_text(json.dumps(stats, indent=1) + "\n")
    print(json.dumps(stats), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
