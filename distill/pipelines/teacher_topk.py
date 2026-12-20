#!/usr/bin/env python3
"""Teacher top-20 log-probabilities on the M3 verdict token, for logit distillation (DISTILL spec B.3).

    python3 distill/pipelines/teacher_topk.py --data distill/data/m3/chat-varied --out distill/data/m3/chat-varied-kd

For each training conversation the teacher (intent-checker:v1 in Ollama) is given the exact
prompt the student trains on (Qwen3.5 chat template, thinking off) followed by the answer up to
the verdict word, '{"line": N, "verdict": "', in raw mode, and asked for 1 token with
top_logprobs=20. The answer's own line number is kept (teacher forcing), so the distribution is
the teacher's belief over followed / violated / unsure for that row.

Only the verdict position is distilled: it is the one token that decides the result, and the
tokenizers of Qwen3.5 0.8B, 2B and 4B are identical (same tokenizer.json; recorded in DECISIONS.md),
so the token strings map to the same ids for teacher and student.

Each output row gets "kd": {"top": [[token, logprob], ...]}. Rows the teacher could not answer
keep no "kd" and train on the label only. Resumable: answers are cached in
distill/data/m3/teacher_topk_cache.jsonl by a hash of the prompt.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import read_jsonl, write_jsonl  # noqa: E402

D = HERE.parent / "data" / "m3"
OLLAMA = "http://localhost:11434"


def render(messages: list[dict]) -> str:
    """Same text train_distill.render_prompt gets from apply_chat_template (checked there at start)."""
    # the Qwen3.5 template trims each message's content
    return (f"<|im_start|>system\n{messages[0]['content'].strip()}<|im_end|>\n"
            f"<|im_start|>user\n{messages[1]['content'].strip()}<|im_end|>\n"
            "<|im_start|>assistant\n<think>\n\n</think>\n\n")


def prefix(answer: str) -> str:
    return '{"line": %d, "verdict": "' % json.loads(answer)["line"]


def ask(prompt: str, model: str) -> list | None:
    body = {"model": model, "prompt": prompt, "raw": True, "stream": False, "logprobs": True,
            "top_logprobs": 20, "options": {"num_predict": 1, "temperature": 0}}
    req = urllib.request.Request(f"{OLLAMA}/api/generate", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        out = json.load(urllib.request.urlopen(req, timeout=300))
        top = out["logprobs"][0]["top_logprobs"]
        return [[d["token"], d["logprob"]] for d in top]
    except Exception as e:  # noqa: BLE001
        print(f"teacher failed: {type(e).__name__}: {e}", file=sys.stderr)
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--teacher", default="intent-checker:v1")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args(argv)
    rows = read_jsonl(Path(args.data) / "train.jsonl")
    cache_path = D / "teacher_topk_cache.jsonl"
    cache = {r["key"]: r["top"] for r in read_jsonl(cache_path)} if cache_path.exists() else {}
    prompts = {}
    for r in rows:
        p = render(r["messages"]) + prefix(r["messages"][2]["content"])
        k = hashlib.sha256((args.teacher + "\n" + p).encode()).hexdigest()
        r["_key"] = k
        if k not in cache:
            prompts[k] = p
    print(f"{len(rows)} rows, {len(prompts)} prompts to ask ({len(cache)} cached)", file=sys.stderr)
    todo = list(prompts.items())
    started = time.time()
    with cache_path.open("a", encoding="utf-8") as f, ThreadPoolExecutor(args.workers) as pool:
        for at in range(0, len(todo), 20):
            chunk = todo[at:at + 20]
            for (k, _), top in zip(chunk, pool.map(lambda kv: ask(kv[1], args.teacher), chunk)):
                if top:
                    cache[k] = top
                    f.write(json.dumps({"key": k, "top": top}) + "\n")
            f.flush()
            print(f"{at + len(chunk)}/{len(todo)} asked ({time.time() - started:.0f}s)", file=sys.stderr)
    have = 0
    for r in rows:
        top = cache.get(r.pop("_key"))
        if top:
            r["kd"] = {"top": top}
            have += 1
    write_jsonl(Path(args.out) / "train.jsonl", rows)
    write_jsonl(Path(args.out) / "val.jsonl", read_jsonl(Path(args.data) / "val.jsonl"))
    print(f"{have} of {len(rows)} rows have teacher top-20", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
