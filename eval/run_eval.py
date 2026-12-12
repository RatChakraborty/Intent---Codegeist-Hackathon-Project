#!/usr/bin/env python3
"""Runs the checker over a labeled split and prints metrics.

    python3 eval/run_eval.py --split pilot|train|val|test [--prompt PATH] [--model NAME] [--claude]

Each row goes through the production call_model and parse_verdict from checker/check.py.
--claude replaces the local Ollama call with claude-sonnet-5-5 through the Anthropic API.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CLAUDE_MODEL, ROOT, claude_call_factory, load_checker, load_split  # noqa: E402
from score import metrics, score  # noqa: E402

CALL_TIMEOUT = 180


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True, choices=["pilot", "train", "val", "test"])
    parser.add_argument("--prompt", default=str(ROOT / "checker" / "prompt.txt"))
    parser.add_argument("--model", default=None, help="Ollama model tag (default qwen3.5:4b)")
    parser.add_argument("--ollama", default=None, help="Ollama URL (default http://localhost:11434)")
    parser.add_argument("--claude", action="store_true", help="use claude-sonnet-5-5 instead of Ollama")
    args = parser.parse_args(argv)

    checker = load_checker()
    prompt = Path(args.prompt).read_text(encoding="utf-8")
    model = CLAUDE_MODEL if args.claude else (args.model or checker.DEFAULT_MODEL)
    url = args.ollama or checker.DEFAULT_OLLAMA
    call = claude_call_factory() if args.claude else checker.call_model

    out_rows = []
    rows = load_split(args.split)
    for i, row in enumerate(rows, 1):
        started = time.monotonic()
        error = None
        try:
            raw = call(prompt, row["decision"], row["diff"], model, url, CALL_TIMEOUT)
            parsed = checker.parse_verdict(raw, row["diff"])
        except Exception as e:
            raw, error = "", f"{type(e).__name__}: {e}"
            parsed = {"verdict": "unsure", "evidence": f"{checker.ERROR_PREFIX} {error}"}
        seconds = time.monotonic() - started
        points, feedback = score(parsed["verdict"], row["label"], row.get("why", ""))
        out_rows.append({
            "id": row.get("id"), "expected": row["label"], "predicted": parsed["verdict"],
            "evidence": parsed["evidence"], "score": points, "feedback": feedback,
            "seconds": round(seconds, 3), "raw": raw, "error": error,
        })
        print(f"[{i}/{len(rows)}] {row.get('id')}: expected {row['label']}, got {parsed['verdict']} "
              f"({seconds:.1f}s)", file=sys.stderr)

    result = metrics(out_rows)
    result.update({"split": args.split, "model": model, "prompt": args.prompt})
    out_dir = ROOT / "eval" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"{args.split}-{re.sub(r'[^A-Za-z0-9_.-]', '_', model)}-{stamp}.jsonl"
    with out_path.open("w", encoding="utf-8") as f:
        for r in out_rows:
            f.write(json.dumps(r) + "\n")
    print(json.dumps(result, indent=2))
    print(f"per-row output: {out_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
