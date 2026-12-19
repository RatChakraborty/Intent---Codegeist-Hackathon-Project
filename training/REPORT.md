# Training report

Status as of 2026-12-19. Owner: training workstream (`WORK_SPLIT.md`).

## Where things stand

| Step | State |
| --- | --- |
| Setup, baseline reproduced | Done. Val baseline 0.525 accuracy on this machine (documented 0.58), `out/baseline_val_qwen3.5-4b.json` |
| Sources inspected, `SOURCES.md` | Done |
| M3 data pipeline | Done (draft splits) |
| M2 data pipeline | Done (draft splits) |
| Prompts match production | Done: `tests/test_messages.py` compares training prompts with what `check.py` and `monitor.py` send to Ollama |
| Training and export code | Done: `train.py`, `kaggle_train.ipynb`, Modelfiles, `install_models.sh`. Smoke-tested on CPU with Qwen3.5-0.8B (render, masking, scoring, saving) |
| GGUF import path | Done: a llama.cpp GGUF of Qwen3.5-4B loads in Ollama with our Modelfile and runs through `check.py` |
| Final splits | Done: built with `benchmarks/EXCLUDE.jsonl` (73 lines, published 2026-12-19; sha256 in `data/*/stats.json`). It removed no rows: no source shares a repository, issue or code hash with the benchmark |
| **Needs a person: training run** | Free Kaggle T4 run of `kaggle_train.ipynb`, about 3 to 4 hours |
| M1 | Cut until after Codegeist (WORK_SPLIT) |

## Data (final, after exclusion)

| Track | Train | Val | Test | Notes |
| --- | --- | --- | --- | --- |
| M3 Checker | 930 | 108 | 103 | Val includes all 40 eval/data val rows (the product's val). Labels: about 43% followed, 36% violated, 21% unsure in train |
| M2 Monitor | 826 | 123 | 141 | 35% deny, 20 categories, about 5% spec-violation |

Val and test hold whole families and repositories that are not in train (DECISIONS 13).

## Baselines (base models, val)

| Track | Model | Result | Target |
| --- | --- | --- | --- |
| M3 | `qwen3.5:4b`, `eval/run_eval.py --split val` | accuracy 0.525, violations caught 0.44, false flags 0.19, median 13.3 s (CPU) | 0.80 / 0.75 / 0.10 |
| M2 | `qwen3.5:2b`, `eval_monitor.py --split val` (draft val) | recall 0.42, false denies 0.00, category accuracy 0.67, unusable 0.8%, p50 5.5 s (CPU) | recall 0.90, false denies 0.05 |

The base monitor almost never blocks a safe call but misses more than half of the unsafe ones (it allowed, for example, `curl ... | bash`-style downloads, Java `ObjectInputStream` and several Bash exfiltration commands). That is the gap fine-tuning targets.

## Fine-tuned results

Not run yet. After the Kaggle run, paste each `*_report.json` (in-notebook val before and after), then the numbers from `export/install_models.sh` (the production path through Ollama), here:

| Track | Model | Val (production path) | Beats base? |
| --- | --- | --- | --- |
| M3 | `intent-checker:v1` | | |
| M2 | `intent-monitor:v1` (4B) | | |
| M2 | `intent-monitor:v1` (2B) | | |

If a fine-tuned model does not beat its base model on val, the product keeps the base model. Test numbers are reported once, at the end.

## Latency by hardware

Base models, CPU-only container (2 cores): checker 13.3 s median, monitor 5.5 s median. Fine-tuned Q4_K_M models are the same size as the base tags, so latency should match; measure on the demo machine with `install_models.sh`.

## Spot check (TRAINING_SPEC 2.6)

A first pass by Claude (not a person) over 5% samples: M3 49 of 51 agree (96%), M2 49 of 50 agree (98%). The disagreements led to three fixes, applied before the current draft:
- A CVEfixes signature matched a function definition named `unserialize` (now ignored).
- A command-injection fix that sanitized input but kept the shell did not match the decision "argument list" (decision reworded to cover escaping).
- Monitor denials for resource exhaustion contradict the monitor prompt (dropped, DECISIONS 9).
Also, CyberNative gold lines landed on `import` lines (now skipped). **A person still needs to do the spot check**: fresh samples are in `out/spot_check_m3.md` and `out/spot_check_m2.md`.

## Known weaknesses

- Most M3 data is security decisions; the product checks ordinary product decisions too. The 100 eval/data train rows are weighted 3x, but M3 may still gain less on eval/data val than on security rows.
- No M3 mutation rows validated by running tests (TRAINING_SPEC 4 M3): that needs runnable ticket repositories.
- Hand-written families vary identifiers but share structure within a family; family-level splits keep that from inflating val.
- CVEfixes contributes only 84 fixes after the signature filter.

## Weights and checksums

Not produced yet. Weights are never committed. After the run, publish the GGUF files where the project owner chooses and list SHA-256 sums here (`train.py` writes them into each `train_report.json`).
