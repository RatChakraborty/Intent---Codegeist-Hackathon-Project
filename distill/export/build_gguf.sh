#!/usr/bin/env bash
# Fallback when Unsloth's GGUF export fails: converts a merged 16-bit model folder to GGUF with
# llama.cpp (Q8_0 directly, Q4_K_M with llama-quantize). Works on a Mac or Linux, no GPU needed.
#
#   bash training/export/build_gguf.sh <merged-model-folder> <name>     # e.g. ./m3/merged intent-checker-v1
set -euo pipefail
MODEL="${1:?merged model folder}"
NAME="${2:?output name}"
LLAMA="${LLAMA_CPP_DIR:-$HOME/llama.cpp}"
if [ ! -d "$LLAMA" ]; then
  git clone --depth 1 https://github.com/ggml-org/llama.cpp "$LLAMA"
fi
python3 -m pip install -q -r "$LLAMA/requirements/requirements-convert_hf_to_gguf.txt"
python3 "$LLAMA/convert_hf_to_gguf.py" "$MODEL" --outtype q8_0 --outfile "$NAME-Q8_0.gguf"
python3 "$LLAMA/convert_hf_to_gguf.py" "$MODEL" --outtype f16 --outfile "$NAME-F16.gguf"
if ! command -v llama-quantize >/dev/null; then
  if command -v brew >/dev/null; then brew install llama.cpp; else
    cmake -S "$LLAMA" -B "$LLAMA/build" && cmake --build "$LLAMA/build" --target llama-quantize -j
    export PATH="$LLAMA/build/bin:$PATH"
  fi
fi
llama-quantize "$NAME-F16.gguf" "$NAME-Q4_K_M.gguf" Q4_K_M
rm -f "$NAME-F16.gguf"
shasum -a 256 "$NAME-Q8_0.gguf" "$NAME-Q4_K_M.gguf"
