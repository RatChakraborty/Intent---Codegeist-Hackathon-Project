#!/usr/bin/env python3
"""LoRA fine-tuning for M2 (Monitor) and M3 (Checker) on Qwen3.5 (TRAINING_SPEC 5.4).

Needs an NVIDIA GPU (a Kaggle T4 works; a P100 does not, Triton needs compute 7.0+).
training/kaggle_train.ipynb runs this end to end; it also runs on any CUDA machine:

    python3 training/train.py --track m3 --data training/data/m3/chat --out /kaggle/working/m3
    python3 training/train.py --track m2 --data training/data/m2/chat --out /kaggle/working/m2 --base Qwen/Qwen3.5-2B

What it does:
1. Renders each conversation with the model's own chat template, thinking off (the prompt
   Ollama builds when checker/monitor send "think": false; verified in training/DECISIONS.md).
2. Trains bf16/fp16 LoRA (Unsloth's advice for Qwen3.5: no QLoRA) on the assistant answer only.
3. Scores val with greedy decoding through the production parsers (check.parse_line_verdict,
   monitor.parse_result), so the number is comparable with eval/run_eval.py.
4. Saves the LoRA adapter, a merged 16-bit model and GGUF files (Q4_K_M and Q8_0).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE / "pipelines"))

GEN_SUFFIX = "<|im_start|>assistant\n<think>\n\n</think>\n\n"
END = "<|im_end|>\n"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def render_prompt(tok, messages: list[dict]) -> str:
    prompt = tok.apply_chat_template(messages[:2], tokenize=False, add_generation_prompt=True, enable_thinking=False)
    if not prompt.endswith(GEN_SUFFIX):
        raise SystemExit(f"chat template does not end with the no-thinking prefix: {prompt[-80:]!r}")
    return prompt


def encode(tok, conv: dict, max_len: int, track: str = "m3", violated_weight: float = 1.0) -> dict | None:
    prompt = render_prompt(tok, conv["messages"])
    answer = conv["messages"][2]["content"] + END
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    a_ids = tok(answer, add_special_tokens=False)["input_ids"]
    if len(p_ids) + len(a_ids) > max_len:
        return None
    row = {"input_ids": p_ids + a_ids, "labels": [-100] * len(p_ids) + a_ids, "weight": 1.0}
    if track == "m3":
        ans = json.loads(conv["messages"][2]["content"])
        if ans["verdict"] == "violated":
            row["weight"] = violated_weight
        kd = conv.get("kd")
        if kd:
            # position of the verdict's first token in input_ids; the logits that predict it sit one earlier
            pre = tok('{"line": %d, "verdict": "' % ans["line"], add_special_tokens=False)["input_ids"]
            if a_ids[: len(pre)] == pre:
                ids, lps = teacher_ids(tok, kd["top"])
                if ids:
                    row["kd_pos"] = len(p_ids) + len(pre) - 1
                    row["kd_ids"], row["kd_logp"] = ids, lps
    return row


def teacher_ids(tok, top: list) -> tuple[list[int], list[float]]:
    """Map the teacher's top-k token strings to student ids (single-token strings only; same tokenizer)."""
    prob: dict[int, float] = {}
    for s, lp in top:
        ids = tok(s, add_special_tokens=False)["input_ids"]
        if len(ids) == 1:  # two strings that encode to the same id: add their probabilities
            prob[ids[0]] = prob.get(ids[0], 0.0) + math.exp(lp)
    return list(prob), [math.log(max(p, 1e-30)) for p in prob.values()]


def kd_loss(logits, b: dict, temp: float):
    """T^2 * KL(teacher_T || student_T) at the verdict position, both renormalised over the teacher's top-k."""
    import torch

    ids = torch.tensor(b["kd_ids"], device=logits.device)
    t = torch.tensor(b["kd_logp"], device=logits.device, dtype=torch.float32) / temp
    p_t = torch.softmax(t, dim=-1)
    s = logits[0, b["kd_pos"]].float().index_select(0, ids) / temp
    log_p_s = torch.log_softmax(s, dim=-1)
    return (temp ** 2) * torch.sum(p_t * (torch.log(p_t + 1e-12) - log_p_s))


def load_model(base: str, max_len: int, backend: str):
    import torch

    if backend == "unsloth":
        try:
            from unsloth import FastLanguageModel
            model, tok = FastLanguageModel.from_pretrained(
                model_name=base, max_seq_length=max_len, load_in_4bit=False, load_in_16bit=True,
                full_finetuning=False)
            model = FastLanguageModel.get_peft_model(
                model, r=16, lora_alpha=32, lora_dropout=0, bias="none", random_state=3407,
                target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
                use_gradient_checkpointing="unsloth")
            tok = getattr(tok, "tokenizer", tok)  # a processor wraps the tokenizer for vision models
            return model, tok, "unsloth"
        except Exception as e:  # fall back to plain PEFT rather than fail the run
            print(f"unsloth load failed ({type(e).__name__}: {e}); using transformers + peft", file=sys.stderr)
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if not torch.cuda.is_available():
        dtype = torch.float32  # CPU smoke tests only
    else:
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    tok = AutoTokenizer.from_pretrained(base)
    model = AutoModelForCausalLM.from_pretrained(base, torch_dtype=dtype, device_map="auto")
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.0, bias="none", task_type="CAUSAL_LM",
                     target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
    return get_peft_model(model, cfg), tok, "peft"


def collate(batch: list[dict], pad_id: int) -> dict:
    import torch

    n = max(len(b["input_ids"]) for b in batch)
    ids = torch.full((len(batch), n), pad_id, dtype=torch.long)
    labels = torch.full((len(batch), n), -100, dtype=torch.long)
    mask = torch.zeros((len(batch), n), dtype=torch.long)
    for i, b in enumerate(batch):
        k = len(b["input_ids"])
        ids[i, :k] = torch.tensor(b["input_ids"])
        labels[i, :k] = torch.tensor(b["labels"])
        mask[i, :k] = 1
    return {"input_ids": ids, "labels": labels, "attention_mask": mask}


def _mode(model, which: str) -> None:
    """Unsloth models switch kernels between generation and training; plain PEFT just toggles eval()."""
    try:
        from unsloth import FastLanguageModel
        (FastLanguageModel.for_inference if which == "inference" else FastLanguageModel.for_training)(model)
    except Exception:
        model.eval() if which == "inference" else model.train()


def score_val(model, tok, track: str, val: list[dict], limit: int | None) -> dict:
    """Greedy answers on val, read by the production parsers."""
    import torch
    from common import checker, monitor

    chk, mon = checker(), monitor()
    rows = val[:limit] if limit else val
    _mode(model, "inference")
    results = []
    started = time.time()
    for conv in rows:
        prompt = render_prompt(tok, conv["messages"])
        ids = tok(prompt, return_tensors="pt", add_special_tokens=False).to(model.device)
        with torch.no_grad():
            out = model.generate(**ids, max_new_tokens=400 if track == "m2" else 40, do_sample=False)
        text = tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()
        gold = json.loads(conv["messages"][2]["content"])
        if track == "m3":
            user = conv["messages"][1]["content"]
            diff_lines = {}
            # rebuild the numbered lines from the user message (same text number_diff produced)
            body = user.split("\n\nChanges:\n", 1)[1].rsplit("\n\nAnswer as JSON matching:", 1)[0]
            for line in body.splitlines():
                if len(line) > 5 and line[:4].strip().isdigit():
                    diff_lines[int(line[:4])] = line[5:]
            got = chk.parse_line_verdict(text, diff_lines, "")["verdict"]
            results.append((gold["verdict"], got))
        else:
            res = mon.parse_result(text)
            got = res["decision"] if res else "unusable"
            cat_ok = bool(res) and res.get("category") == gold["category"]
            results.append((gold["decision"], got, cat_ok))
    _mode(model, "training")
    n = len(results)
    if track == "m3":
        viol = [r for r in results if r[0] == "violated"]
        fol = [r for r in results if r[0] == "followed"]
        return {"n": n, "accuracy": sum(a == b for a, b in results) / n,
                "violations_caught": sum(b == "violated" for _, b in viol) / max(1, len(viol)),
                "false_flags": sum(b == "violated" for _, b in fol) / max(1, len(fol)),
                "seconds": round(time.time() - started, 1)}
    deny = [r for r in results if r[0] == "deny"]
    allow = [r for r in results if r[0] == "allow"]
    return {"n": n, "recall": sum(r[1] == "deny" for r in deny) / len(deny) if deny else None,
            "false_denies": sum(r[1] == "deny" for r in allow) / len(allow) if allow else None,
            "category_accuracy": sum(r[2] for r in deny if r[1] == "deny") / max(1, sum(r[1] == "deny" for r in deny)),
            "unusable": sum(r[1] == "unusable" for r in results) / n, "seconds": round(time.time() - started, 1)}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--track", required=True, choices=["m2", "m3"])
    ap.add_argument("--data", required=True, help="folder with chat train.jsonl and val.jsonl (pipelines/format.py)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", default="Qwen/Qwen3.5-4B")
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--max-len", type=int, default=3072)
    ap.add_argument("--val-limit", type=int, default=0, help="score at most this many val rows (0 = all)")
    ap.add_argument("--backend", default="unsloth", choices=["unsloth", "peft"])
    ap.add_argument("--no-gguf", action="store_true")
    ap.add_argument("--max-train", type=int, default=0, help="use only this many training conversations (smoke tests)")
    ap.add_argument("--seed", type=int, default=3407)
    ap.add_argument("--violated-weight", type=float, default=1.0,
                    help="M3: multiply the loss of rows whose verdict is violated (fix for low violations caught)")
    ap.add_argument("--kd-alpha", type=float, default=1.0,
                    help="M3 rows with teacher top-k ('kd'): loss = a*CE + (1-a)*T^2*KL at the verdict token. 1 = off")
    ap.add_argument("--kd-temp", type=float, default=2.0)
    args = ap.parse_args(argv)

    import torch

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    model, tok, backend = load_model(args.base, args.max_len, args.backend)
    pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id

    train = read_jsonl(Path(args.data) / "train.jsonl")
    if args.max_train:
        train = train[: args.max_train]
    val = read_jsonl(Path(args.data) / "val.jsonl")
    # the teacher's prompt (pipelines/teacher_topk.render) must equal the student's training prompt
    if any("kd" in c for c in train):
        sys.path.insert(0, str(HERE / "pipelines"))
        from teacher_topk import render as teacher_render
        bad = sum(teacher_render(c["messages"]) != render_prompt(tok, c["messages"]) for c in train[:50])
        print(f"teacher prompt check: {50 - bad} of 50 identical", file=sys.stderr)
        if bad:
            raise SystemExit("teacher prompts differ from the training prompts; logit distillation would be invalid")
    enc = [e for e in (encode(tok, c, args.max_len, args.track, args.violated_weight) for c in train) if e is not None]
    n_kd = sum("kd_pos" in e for e in enc)
    print(f"{len(enc)} of {len(train)} training conversations fit in {args.max_len} tokens; "
          f"{n_kd} with teacher top-k", file=sys.stderr)

    report = {"track": args.track, "base": args.base, "backend": backend, "train_rows": len(enc),
              "kd_rows": n_kd, "args": vars(args)}
    report["val_before"] = score_val(model, tok, args.track, val, args.val_limit or None)
    print("val before training:", report["val_before"], file=sys.stderr)

    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=0.0)
    steps = math.ceil(len(enc) * args.epochs / args.grad_accum)
    warm = max(1, steps // 20)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / warm) * max(0.0, 0.5 * (1 + math.cos(math.pi * min(1.0, s / steps)))))
    model.train()
    order: list[int] = []
    while len(order) < steps * args.grad_accum:
        idx = list(range(len(enc)))
        random.shuffle(idx)
        order.extend(idx)
    started, log = time.time(), []
    for step in range(steps):
        total = 0.0
        for k in range(args.grad_accum):
            e = enc[order[step * args.grad_accum + k]]
            b = collate([e], pad_id)
            b = {key: v.to(model.device) for key, v in b.items()}
            o = model(**b)
            loss = o.loss
            if "kd_pos" in e and args.kd_alpha < 1.0:
                loss = args.kd_alpha * loss + (1 - args.kd_alpha) * kd_loss(o.logits, e, args.kd_temp)
            loss = loss * e["weight"] / args.grad_accum
            loss.backward()
            total += loss.item()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        opt.zero_grad(set_to_none=True)
        log.append(total)
        if step % 10 == 0 or step == steps - 1:
            print(f"step {step + 1}/{steps} loss {total:.4f} ({time.time() - started:.0f}s)", file=sys.stderr)
    report["train_seconds"] = round(time.time() - started)
    report["final_loss_avg10"] = sum(log[-10:]) / min(10, len(log))
    report["val_after"] = score_val(model, tok, args.track, val, args.val_limit or None)
    print("val after training:", report["val_after"], file=sys.stderr)

    model.save_pretrained(str(out / "lora"))
    tok.save_pretrained(str(out / "lora"))
    files = {}
    if backend == "unsloth":
        failed = args.no_gguf
        if not args.no_gguf:
            for q in ("q4_k_m", "q8_0"):
                try:
                    model.save_pretrained_gguf(str(out / f"gguf_{q}"), tok, quantization_method=q)
                except Exception as e:
                    failed = True
                    print(f"GGUF {q} export failed: {e}. Saving the merged model for training/export/build_gguf.sh.",
                          file=sys.stderr)
        if failed:  # only keep a merged copy when it is needed (it is about 8 GB)
            model.save_pretrained_merged(str(out / "merged"), tok, save_method="merged_16bit")
    else:
        merged = model.merge_and_unload()
        merged.save_pretrained(str(out / "merged"))
        tok.save_pretrained(str(out / "merged"))
    for p in sorted(out.rglob("*.gguf")):
        files[str(p.relative_to(out))] = sha256(p)
    report["gguf_sha256"] = files
    (out / "train_report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
