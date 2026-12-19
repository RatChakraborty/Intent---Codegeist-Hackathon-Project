#!/usr/bin/env python3
"""M3 source 1: eval/data/train.jsonl and val.jsonl, with the gold line the checker should name.

The checker's line mode answers {line, verdict}. eval/data rows carry the verdict and a `why`
that quotes code in backticks, so the gold line is the changed line holding the quoted code.
Rows the quotes cannot settle are labeled by hand in line_overrides.json (labeler "teacher:...").

train.jsonl -> split train, val.jsonl -> split val. eval/data/test.jsonl is never read.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, ROOT, checker, write_jsonl  # noqa: E402

OVERRIDES = Path(__file__).resolve().parent / "line_overrides.json"
TEACHER = "teacher:claude-opus-5-5"


def _squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def gold_line(row: dict, lines: dict[int, str]) -> tuple[int | None, str]:
    """(line, how). Changed (+/-) lines are preferred; followed may also point at a context line."""
    quotes = [q for q in re.findall(r"`([^`]+)`", row.get("why", "")) if len(_squash(q)) >= 3]
    quotes.sort(key=lambda q: -len(_squash(q)))  # the longest quote is the most specific
    want = ("+", "-") if row["label"] == "violated" else ("+", "-", " ")
    for q in quotes:
        sq = _squash(q)
        hits = [n for n, text in lines.items() if text[:1] in want and sq in _squash(text[1:])]
        changed = [n for n in hits if lines[n][:1] in "+-"]
        if row["label"] == "violated":
            # the line that does the wrong thing is an added line; a removed one if nothing was added
            plus = [n for n in changed if lines[n][:1] == "+"]
            pick = plus or changed
        else:
            pick = [n for n in changed if lines[n][:1] == "+"] or changed or hits
        if len(pick) >= 1:
            return pick[0], f"quote:{q}"
    return None, "unmatched"


def build(split: str) -> list[dict]:
    chk = checker()
    overrides = json.loads(OVERRIDES.read_text()) if OVERRIDES.exists() else {}
    src = ROOT / "eval" / "data" / f"{split}.jsonl"
    out, unmatched = [], []
    for raw in src.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        row = json.loads(raw)
        _, lines = chk.number_diff(row["diff"])
        if row["id"] in overrides:
            line, how, labeler = overrides[row["id"]]["line"], "override", TEACHER
        else:
            line, how = gold_line(row, lines)
            labeler = "human:eval-data+rule:why-quote"
            if line is None and row["label"] == "unsure":
                line, how = 0, "unsure-no-quote"
        if line is None:
            unmatched.append(row["id"])
            continue
        if row["label"] == "violated" and lines.get(line, " ")[:1] not in "+-":
            raise SystemExit(f"{row['id']}: violated gold line {line} is not a changed line")
        out.append({
            "id": f"m3-eval-{row['id']}", "source": f"eval/data/{split}.jsonl", "repo": "intent/eval-data",
            "license": "project-internal", "labeler": labeler, "split": split,
            "decision": row["decision"], "diff": row["diff"], "label": row["label"], "why": row.get("why", ""),
            "line": int(line), "line_how": how, "codes": [row["diff"]], "kind": "eval-data",
        })
    if unmatched:
        print(f"{split}: {len(unmatched)} rows need a line in {OVERRIDES.name}: {', '.join(unmatched)}",
              file=sys.stderr)
    return out


def main() -> int:
    for split in ("train", "val"):
        rows = build(split)
        write_jsonl(DATA / "interim" / f"m3_eval_{split}.jsonl", rows)
        print(f"{split}: {len(rows)} rows", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
