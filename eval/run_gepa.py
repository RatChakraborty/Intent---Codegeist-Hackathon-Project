#!/usr/bin/env python3
"""Optimizes a checker prompt (default the line-mode prompt.txt; --mode picks another) with GEPA on the train and val splits. Never loads the test split.

    python3 eval/run_gepa.py [--max-metric-calls 800] [--model NAME] [--ollama URL]

The result is written to checker/prompt.optimized.txt. Replace the mode's prompt only after a person
compares both prompts on val with run_eval.py.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import gepa
from gepa import EvaluationBatch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, load_checker, load_split  # noqa: E402
from score import score  # noqa: E402

REFLECTION_LM = "anthropic/claude-sonnet-5-5"
CALL_TIMEOUT = 180


class CheckerAdapter:
    """Runs one candidate prompt through the production checker path for each labeled row."""

    def __init__(self, model: str, url: str, mode: str = "line"):
        self.checker = load_checker()
        self.model = model
        self.url = url
        self.mode = mode

    def evaluate(self, batch, candidate, capture_traces=False):
        outputs, scores, trajectories = [], [], []
        for row in batch:
            try:
                parsed = self.checker.judge(self.mode, candidate["prompt"], row["decision"], row["diff"],
                                            self.model, self.url, CALL_TIMEOUT)
            except Exception as e:
                parsed = {"verdict": "unsure", "evidence": f"{self.checker.ERROR_PREFIX} {type(e).__name__}"}
            points, feedback = score(parsed["verdict"], row["label"], row.get("why", ""))
            outputs.append(parsed)
            scores.append(points)
            if capture_traces:
                trajectories.append({"row": row, "output": parsed, "feedback": feedback})
        return EvaluationBatch(outputs=outputs, scores=scores, trajectories=trajectories if capture_traces else None)

    def make_reflective_dataset(self, candidate, eval_batch, components_to_update):
        records = []
        for t in eval_batch.trajectories or []:
            row = t["row"]
            records.append({
                "Inputs": f"Decision: {row['decision']}\n\nChanges:\n{row['diff']}",
                "Generated Outputs": f"verdict={t['output']['verdict']} evidence={t['output']['evidence']}",
                "Feedback": t["feedback"],
            })
        return {name: records for name in components_to_update}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-metric-calls", type=int, default=800)
    parser.add_argument("--model", default=None, help="Ollama model tag (default qwen3.5:4b)")
    parser.add_argument("--ollama", default=None, help="Ollama URL (default http://localhost:11434)")
    parser.add_argument("--mode", default="line", choices=["line", "line_reason", "legacy"],
                        help="checker mode whose prompt is optimized (default line)")
    args = parser.parse_args(argv)

    adapter = CheckerAdapter(args.model or "qwen3.5:4b", args.ollama or "http://localhost:11434", args.mode)
    seed = {"prompt": (ROOT / "checker" / adapter.checker.PROMPT_FILES[args.mode]).read_text(encoding="utf-8")}
    result = gepa.optimize(
        seed_candidate=seed,
        trainset=load_split("train"),
        valset=load_split("val"),
        adapter=adapter,
        reflection_lm=REFLECTION_LM,
        max_metric_calls=args.max_metric_calls,
    )
    best = result.best_candidate["prompt"]
    out = ROOT / "checker" / "prompt.optimized.txt"
    out.write_text(best if best.endswith("\n") else best + "\n", encoding="utf-8")
    print(f"wrote {out}. Compare it with checker/{adapter.checker.PROMPT_FILES[args.mode]} on val "
          f"(run_eval.py --mode {args.mode} --prompt {out}) before replacing it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
