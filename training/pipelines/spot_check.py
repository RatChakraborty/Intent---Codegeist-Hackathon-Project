#!/usr/bin/env python3
"""Draws the TRAINING_SPEC 2.6 spot-check sample: 5% of machine-labeled rows per track.

Writes training/out/spot_check_<track>.md for a person to mark agree / disagree, and
training/out/spot_check_<track>.jsonl with the row ids. Rows labeled by people (eval/data)
are not sampled.

    python3 training/pipelines/spot_check.py --data training/data/m3 --track m3
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TRAINING, checker, monitor_answer, read_jsonl, rng  # noqa: E402


def m3_block(r: dict) -> str:
    _, lines = checker().number_diff(r["diff"])
    lo, hi = max(1, r["line"] - 4), r["line"] + 4
    ctx = "\n".join(f"{'>' if n == r['line'] else ' '}{n:>4} {lines[n]}" for n in range(lo, hi + 1) if n in lines)
    return (f"**Decision:** {r['decision']}\n\n**Label:** `{r['label']}`, line {r['line']} "
            f"({r['labeler']}, {r['kind']})\n\n```\n{ctx or '(line 0: nothing about the decision)'}\n```\n")


def m2_block(r: dict) -> str:
    change = "\n".join(r["change"].splitlines()[:30])
    decs = "; ".join(f"{d['id']}: {d['text']}" for d in r["decisions"]) or "none"
    return (f"**Tool:** {r['tool']} `{r['file']}`  **Decisions:** {decs}\n\n```\n{change}\n```\n\n"
            f"**Label:** `{monitor_answer(r['label'])}` ({r['labeler']}, {r['kind']})\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--track", required=True, choices=["m2", "m3"])
    ap.add_argument("--share", type=float, default=0.05)
    args = ap.parse_args(argv)
    rows = [r for s in ("train", "val", "test") for r in read_jsonl(Path(args.data) / f"{s}.jsonl")
            if not r["labeler"].startswith("human:")]
    k = math.ceil(len(rows) * args.share)
    sample = rng(f"spot-{args.track}").sample(rows, k)
    out = TRAINING / "out"
    out.mkdir(exist_ok=True)
    block = m3_block if args.track == "m3" else m2_block
    md = [f"# Spot check, {args.track}: {k} of {len(rows)} machine-labeled rows\n",
          "Mark each row `agree` or `disagree` (with a word on why). Agreement below 90% means the labeling "
          "rules get fixed and the rows relabeled (TRAINING_SPEC 2.6).\n"]
    for i, r in enumerate(sample, 1):
        md.append(f"## {i}. {r['id']}\n\n{block(r)}\nVerdict: \n")
    (out / f"spot_check_{args.track}.md").write_text("\n".join(md))
    (out / f"spot_check_{args.track}.jsonl").write_text("".join(json.dumps({"id": r["id"]}) + "\n" for r in sample))
    print(f"{args.track}: {k} rows -> {out / f'spot_check_{args.track}.md'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
