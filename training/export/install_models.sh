#!/usr/bin/env bash
# Creates intent-checker:v1 and intent-monitor:v1 in Ollama from GGUF files downloaded from the
# Kaggle run, then checks them through the production code paths.
#
#   bash training/export/install_models.sh ~/Downloads/kaggle-output
#
# The folder must hold the Q4_K_M GGUF files from m3/ and m2_4b/ (or m2_2b/). Names are found by
# pattern, so Unsloth's file names work as they are.
set -euo pipefail
SRC="${1:?usage: install_models.sh <folder with the downloaded .gguf files>}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
WORK="$(mktemp -d)"

pick() {  # pick <subfolder pattern> -> the Q4_K_M gguf under it
  find "$SRC" -path "*$1*" -iname '*q4_k_m*.gguf' | head -n 1
}

CHECKER="$(pick m3)"
MONITOR="$(pick m2_4b)"
[ -n "$MONITOR" ] || MONITOR="$(pick m2_2b)"
[ -n "$CHECKER" ] || { echo "no Q4_K_M gguf under */m3/ in $SRC"; exit 1; }
[ -n "$MONITOR" ] || { echo "no Q4_K_M gguf under */m2_4b/ or */m2_2b/ in $SRC"; exit 1; }

ln -sf "$CHECKER" "$WORK/intent-checker-v1-Q4_K_M.gguf"
ln -sf "$MONITOR" "$WORK/intent-monitor-v1-Q4_K_M.gguf"
cp "$HERE/Modelfile.checker" "$HERE/Modelfile.monitor" "$WORK/"
(cd "$WORK" && ollama create intent-checker:v1 -f Modelfile.checker && ollama create intent-monitor:v1 -f Modelfile.monitor)
shasum -a 256 "$CHECKER" "$MONITOR"

cd "$ROOT"
echo "== Checker on val, fine-tuned"
python3 eval/run_eval.py --split val --model intent-checker:v1 | tee "$ROOT/training/out/val_intent-checker-v1.json"
echo "== Monitor on val, fine-tuned and base"
python3 training/eval_monitor.py --split val --model intent-monitor:v1 | tee "$ROOT/training/out/val_intent-monitor-v1.json"
python3 training/eval_monitor.py --split val --model qwen3.5:2b | tee "$ROOT/training/out/val_monitor_base_qwen3.5-2b.json"
