"""Chat messages for fine-tuning, built with the production message builders.

System prompt is exactly checker/prompt.txt (M3) or checker/monitor_prompt.txt (M2); the user
turn is exactly what production sends; the assistant turn is exactly the JSON answer
(TRAINING_SPEC 5.4). tests/test_messages.py proves the match.

    python3 training/pipelines/format.py --data training/data/m3 --track m3 --out training/data/m3/chat
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (checker_answer, checker_prompt, checker_user_message, monitor, monitor_answer,  # noqa: E402
                    monitor_prompt, read_jsonl, write_jsonl)


def chat_messages_m3(row: dict) -> list[dict]:
    user, _ = checker_user_message(row["decision"], row["diff"])
    return [{"role": "system", "content": checker_prompt()},
            {"role": "user", "content": user},
            {"role": "assistant", "content": checker_answer(row["line"], row["label"])}]


def chat_messages_m2(row: dict) -> list[dict]:
    mon = monitor()
    user = mon.build_message(row["tool"], row["file"], row["decisions"], row["lessons"], row["change"])
    return [{"role": "system", "content": monitor_prompt()},
            {"role": "user", "content": user},
            {"role": "assistant", "content": monitor_answer(row["label"])}]


# eval/data rows are the closest match to what the product checks; weight them up in training
WEIGHTS = {"eval-data": 3}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--track", required=True, choices=["m2", "m3"])
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    build = chat_messages_m3 if args.track == "m3" else chat_messages_m2
    for split in ("train", "val"):
        rows = read_jsonl(Path(args.data) / f"{split}.jsonl")
        out = []
        for r in rows:
            n = WEIGHTS.get(r.get("kind", ""), 1) if split == "train" else 1
            out.extend({"id": r["id"], "messages": build(r)} for _ in range(n))
        write_jsonl(Path(args.out) / f"{split}.jsonl", out)
        print(f"{args.track} {split}: {len(out)} conversations", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
