"""Train a distilled student on Modal (instead of Kaggle).

    modal run distill/modal_train.py --track m2 --base Qwen/Qwen3.5-0.8B --tag m2-0.8b-seq
    modal run distill/modal_train.py --track m3 --base Qwen/Qwen3.5-2B --tag m3-2b-seq

Runs distill/train_distill.py (the copy of training/train.py) with the PEFT backend on one
L4 GPU. The repo's checker/ and distill/ folders are copied into the image so the training
prompts come from the production code. Outputs (LoRA, merged model, train_report.json) go
to the Modal volume `intent-distill` under /<tag>; the report is also copied back to
distill/out/<tag>_report.json.
"""
from __future__ import annotations

import json
import pathlib
import subprocess

import modal

REPO = pathlib.Path(__file__).resolve().parents[1]

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("torch", "transformers>=5.0", "peft>=0.17", "accelerate>=1.10", "huggingface_hub>=0.34",
                 "kernels==0.19.1", "einops")
    .add_local_dir(REPO / "checker", "/repo/checker")
    .add_local_dir(REPO / "distill", "/repo/distill", ignore=["out", "**/__pycache__"])
)
vol = modal.Volume.from_name("intent-distill", create_if_missing=True)
app = modal.App("intent-distill", image=image)


@app.function(gpu="L4", timeout=4 * 3600, volumes={"/out": vol})
def train(track: str, base: str, tag: str, epochs: float, max_len: int, extra: list[str], chat: str = "chat") -> dict:
    out = f"/out/{tag}"
    cmd = ["python", "/repo/distill/train_distill.py", "--track", track, "--base", base,
           "--data", f"/repo/distill/data/{track}/{chat}", "--out", out, "--backend", "peft",
           "--no-gguf", "--epochs", str(epochs), "--max-len", str(max_len), *extra]
    r = subprocess.run(cmd, capture_output=True, text=True)
    pathlib.Path(out).mkdir(parents=True, exist_ok=True)
    pathlib.Path(out, "train.log").write_text(r.stdout + "\n" + r.stderr)
    vol.commit()
    if r.returncode:
        raise RuntimeError("training failed:\n" + r.stderr[-4000:])
    return json.loads(pathlib.Path(out, "train_report.json").read_text())


@app.local_entrypoint()
def main(track: str, base: str, tag: str, epochs: float = 3.0, max_len: int = 3072, extra: str = "", chat: str = "chat"):
    report = train.remote(track, base, tag, epochs, max_len, extra.split(), chat)
    dest = REPO / "distill" / "out" / f"{tag}_report.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report.get(k) for k in ("track", "base", "train_rows", "val_before", "val_after")}, indent=2))
