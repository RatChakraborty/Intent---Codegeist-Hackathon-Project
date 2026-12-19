# Training workstream

Fine-tunes the two local models (`TRAINING_SPEC.md`): the Checker (M3, `intent-checker:v1`) and the Monitor (M2, `intent-monitor:v1`). Status and numbers are in `REPORT.md`; choices are in `DECISIONS.md`; sources and licenses in `SOURCES.md`.

Nothing here costs money. Training runs on a free Kaggle GPU; evaluation runs on any machine with Ollama.

## Layout

| Path | What it is |
| --- | --- |
| `pipelines/` | One script per source, then `build_m2.py` / `build_m3.py` assemble, filter, split and balance |
| `pipelines/families.py`, `bash_templates.py` | Hand-written vulnerable / fixed code families and Bash commands |
| `pipelines/format.py` | Chat messages for fine-tuning, built with the production message builders |
| `data/interim/` | Rows per source before splitting |
| `data/draft/` | Built with `--draft` when no exclusion list exists (not committed) |
| `data/m2`, `data/m3` | Final splits, written only when the exclusion list exists |
| `train.py` | LoRA fine-tuning, val scoring through production parsers, GGUF export |
| `kaggle_train.ipynb` | Runs everything on a free Kaggle T4 |
| `eval_monitor.py` | Monitor eval through `checker/monitor.py` |
| `export/` | Ollama Modelfiles, install script, llama.cpp fallback |
| `tests/` | Prompts match production byte for byte; pipeline contracts |
| `out/` | Baselines, spot-check samples, eval summaries |

## Set up (data and evaluation)

```bash
python3 -m pip install -r training/requirements.txt
```

```bash
ollama pull qwen3.5:4b && ollama pull qwen3.5:2b
```

Baseline check (should land near the documented 0.58 val accuracy; this machine got 0.525, `out/baseline_val_qwen3.5-4b.json`):

```bash
python3 eval/run_eval.py --split val
```

## Build the data

```bash
python3 training/pipelines/m3_eval_rows.py
python3 training/pipelines/src_cybernative_v2.py
python3 training/pipelines/src_cvefixes.py
```

Then, once the benchmark owner has published `benchmarks/EXCLUDE.jsonl` (fetch it from the `benchmarks` branch, nothing else from that branch):

```bash
git show origin/benchmarks:benchmarks/EXCLUDE.jsonl > benchmarks/EXCLUDE.jsonl
python3 training/pipelines/build_m3.py
python3 training/pipelines/build_m2.py
```

Without the list the builders refuse to write final splits. `--draft` builds into `data/draft/` instead.

```bash
python3 -m pytest -q training/tests
```

## Train (free, on Kaggle)

1. Push this branch (the notebook clones `training` from GitHub).
2. On kaggle.com: New Notebook, File, Import Notebook, pick `training/kaggle_train.ipynb`.
3. Settings: Accelerator **GPU T4 x2** (not P100), Internet **On**.
4. Run all. About 3 to 4 hours. Download the `.gguf` files and `*_report.json` from the Output tab.

## Install and evaluate the models (any Mac or Linux machine with Ollama)

```bash
bash training/export/install_models.sh ~/Downloads/<kaggle-output-folder>
```

This creates `intent-checker:v1` and `intent-monitor:v1` (Modelfiles with no system prompt), then runs `eval/run_eval.py --split val --model intent-checker:v1` and `training/eval_monitor.py` on both the fine-tuned and base monitor. Copy the numbers into `REPORT.md`. Adopt a fine-tuned model only if it beats the base model on val.

If Unsloth's GGUF export failed on Kaggle, convert the merged model with `training/export/build_gguf.sh`.
