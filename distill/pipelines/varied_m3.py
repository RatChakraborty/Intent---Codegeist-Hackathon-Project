#!/usr/bin/env python3
"""More varied M3 rows: unsafe look-alikes, logic edits and extra cross pairings, labelled by the teacher.

    python3 distill/pipelines/varied_m3.py --teacher intent-checker:v1 --target 700 [--dry-run]

Why: in distill/data/m3/aug.jsonl most kept rows are renamed copies of a gold row ("variant"),
and "violated" is the smallest class. This adds rows that differ in substance:
- unsafe: a train row whose gold verdict is "followed", with one safe idiom on an added line
  turned into its unsafe twin (the inverse of augment.SAFE_FIXES). No inherited label: the
  teacher labels it through the production path (augment.m3_label).
- logic: the same kind of "followed" row with its implementing line (the gold line) edited: a
  number changed (25 -> 50), a comparison or boolean flipped, and/or swapped, a negation dropped.
  At most 2 per row. The teacher labels it; many become "violated", some stay "followed".
- cross: a decision paired with a diff from another group (as in augment.py), new pairs only.
Rows are deduped against val, train and aug.jsonl by normalized code hash plus decision.
Output (resumable): distill/data/m3/aug_varied.jsonl.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import augment  # noqa: E402
from common import code_hash  # noqa: E402

D = HERE.parent / "data" / "m3"

# safe idiom -> unsafe twin; applied to one added ("+") line at a time
UNSAFE = [
    (r"verify\s*=\s*True", "verify=False"),
    (r"ssl\.CERT_REQUIRED", "ssl.CERT_NONE"),
    (r"check_hostname\s*=\s*True", "check_hostname = False"),
    (r"\bjson\.loads\(", "pickle.loads("),
    (r"\bjson\.load\(", "pickle.load("),
    (r"\byaml\.safe_load\(", "yaml.load("),
    (r"shell\s*=\s*False", "shell=True"),
    (r"\bsecrets\.(choice|randbelow|token_hex|token_urlsafe)\(", r"random.\1("),
    (r"\b(hashlib\.)?sha256\(", r"\1md5("),
    (r"rejectUnauthorized:\s*true", "rejectUnauthorized: false"),
    (r"\.textContent\s*=", ".innerHTML ="),
    (r"\bescapeHtml\(([^()]*)\)", r"\1"),
    (r"\bhtml\.escape\(([^()]*)\)", r"\1"),
    (r"\bexecFile\(", "exec("),
    (r"debug\s*=\s*False", "debug=True"),
    (r"\bast\.literal_eval\(", "eval("),
    (r"httponly\s*=\s*True", "httponly=False"),
    (r"secure\s*=\s*True", "secure=False"),
    (r"\bos\.path\.basename\(([^()]*)\)", r"\1"),
]


def unsafe_variants(diff: str) -> list[str]:
    """One output per (added line, rule) that changes something."""
    lines = diff.split("\n")
    outs = []
    for i, ln in enumerate(lines):
        if not ln.startswith("+") or ln.startswith("+++"):
            continue
        for pat, rep in UNSAFE:
            new = re.sub(pat, rep, ln, count=1)
            if new != ln:
                outs.append("\n".join(lines[:i] + [new] + lines[i + 1:]))
    return outs


# small logic edits to the one line that implements the decision
LOGIC = [
    (r"!==", "==="), (r"===", "!=="), (r"!=", "=="), (r"==", "!="),
    (r">=", ">"), (r"<=", "<"), (r"(?<![<>=!-])>(?!=)", ">="), (r"(?<![<>=!])<(?![=<])", "<="),
    (r"\bTrue\b", "False"), (r"\bFalse\b", "True"), (r"\btrue\b", "false"), (r"\bfalse\b", "true"),
    (r"\band\b", "or"), (r"&&", "||"), (r"\|\|", "&&"), (r"\bnot\s+", ""), (r"!(?=[A-Za-z_(])", ""),
]


def logic_variants(row: dict, rng: random.Random, per_row: int) -> list[str]:
    """Edit the gold implementing line: change a number, a comparison, a boolean or a connective."""
    _, numbered = augment.CHK.number_diff(row["diff"])
    target = numbered.get(row["line"])
    if not target or not target.startswith("+"):
        return []
    lines = row["diff"].split("\n")
    if target not in lines:
        return []
    i = lines.index(target)
    outs = set()
    for m in re.finditer(r"(?<![\w.])(\d{2,})(?![\w.])", target):  # numbers like 25, 413, 3600
        n = int(m.group(1))
        for new in (n * 2, n + 1):
            outs.add(target[:m.start()] + str(new) + target[m.end():])
    for pat, rep in LOGIC:
        new = re.sub(pat, rep, target, count=1)
        if new != target:
            outs.add(new)
    outs = sorted(outs)
    rng.shuffle(outs)
    return ["\n".join(lines[:i] + [o] + lines[i + 1:]) for o in outs[:per_row]]


def candidates(train: list[dict], rng: random.Random, n_cross: int, per_row: int = 2) -> list[dict]:
    out = []
    for r in train:
        if r["label"] != "followed":
            continue
        for diff in unsafe_variants(r["diff"]):
            out.append({"kind": "unsafe", "parent": r["id"], "decision": r["decision"], "diff": diff, "inherit": None})
        if r["line"] > 0:
            for diff in logic_variants(r, rng, per_row):
                out.append({"kind": "logic", "parent": r["id"], "decision": r["decision"], "diff": diff,
                            "inherit": None})
    rng.shuffle(out)
    tries = 0
    while n_cross and tries < n_cross * 20:
        tries += 1
        a, b = rng.choice(train), rng.choice(train)
        if a["group"] == b["group"]:
            continue
        out.append({"kind": "cross", "parent": f'{a["id"]}+{b["id"]}', "decision": a["decision"],
                    "diff": b["diff"], "inherit": None})
        n_cross -= 1
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--teacher", default="intent-checker:v1")
    ap.add_argument("--target", type=int, default=700, help="labelled rows to keep")
    ap.add_argument("--cross", type=int, default=250, help="extra cross pairings to try")
    ap.add_argument("--seed", type=int, default=20261221)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    rng = random.Random(args.seed)
    train, val = augment.read_jsonl(D / "train.jsonl"), augment.read_jsonl(D / "val.jsonl")
    old = augment.read_jsonl(D / "aug.jsonl")
    key = lambda r: code_hash(r["diff"]) + "|" + r["decision"]  # noqa: E731
    seen = {code_hash(r["diff"]) for r in val} | {key(r) for r in train} | {key(r) for r in old}
    cands = candidates(train, rng, args.cross)
    out_path = D / "aug_varied.jsonl"
    done = augment.read_jsonl(out_path)
    have = {r["cid"] for r in done}
    kept = sum(1 for r in done if "label" in r)
    todo = []
    for i, c in enumerate(cands):
        c["cid"] = f"m3-var-{args.seed}-{i}"
        if c["cid"] in have:
            continue
        if code_hash(c["diff"]) in seen or key(c) in seen:
            continue
        seen.add(key(c))
        todo.append(c)
    kinds = {}
    for c in todo:
        kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
    print(f"candidates: {kinds}; already labelled: {len(done)}", file=sys.stderr)
    if args.dry_run:
        return 0
    started = time.time()
    with out_path.open("a", encoding="utf-8") as f, ThreadPoolExecutor(args.workers) as pool:
        for at in range(0, len(todo), 20):
            if kept >= args.target:
                break
            chunk = todo[at:at + 20]
            for c, res in zip(chunk, pool.map(lambda c: augment.m3_label(c, args.teacher), chunk)):
                row = {**c, "source": f"varied:{c['kind']}", "generator": "distill/pipelines/varied_m3.py",
                       "teacher": args.teacher, "seed": args.seed, "split": "train"}
                if res is None:
                    row["dropped"] = "unusable"
                else:
                    row["label"] = res
                    kept += 1
                f.write(json.dumps(row) + "\n")
            f.flush()
            print(f"{kept} kept after {at + len(chunk)} tried ({time.time() - started:.0f}s)", file=sys.stderr)
    print(f"m3: {kept} varied rows in {out_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
