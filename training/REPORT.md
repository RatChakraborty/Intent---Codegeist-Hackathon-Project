# Training report

Status as of 2026-12-19, 06:30 CT. Owner: training workstream (`WORK_SPLIT.md`). All numbers below are on **val**; no test numbers have been read.

## Recommendation for the product

| Role | Use | Why |
| --- | --- | --- |
| Checker (`check.py`) | **`intent-checker:v1`** | Beats `qwen3.5:4b` on val accuracy (0.775 vs 0.600) and violations caught (0.75 vs 0.50). False flags are higher (0.25 vs 0.19); see below |
| Monitor (`monitor.py`) | **`intent-monitor:v1` (4B)** | Catches 77% of unsafe calls against 47% for today's default `qwen3.5:2b`, with 1.25% false denies |

Neither model reaches every TRAINING_SPEC target yet (table below). Both beat their base models on the main measure, so by the rule in TRAINING_SPEC 5.4 they are the ones to adopt.

## Results through the production path

Kaggle notebook `intent-eval-m2-m3`: Ollama on a T4, Q4_K_M GGUF files, Modelfiles from `export/`, then `eval/run_eval.py --split val` and `training/eval_monitor.py --split val` unchanged. Raw numbers: `out/val_results_production_path.json`.

### Checker (40 rows of eval/data val)

| Model | Accuracy | Violations caught | False flags | Unsure | Median s (T4) |
| --- | --- | --- | --- | --- | --- |
| `qwen3.5:4b` (base) | 0.600 | 0.50 | 0.19 | 0.08 | 0.71 |
| **`intent-checker:v1`** | **0.775** | **0.75** | 0.25 | 0.18 | 0.67 |
| Target | 0.80 | 0.75 | 0.10 | | |

Violations caught meets its target; accuracy is 0.025 short. False flags went up: on 16 followed rows that is 4 flagged against 3 before. Val has only 40 rows, so one row moves accuracy by 0.025.

### Monitor (123 rows of training/data/m2 val)

| Model | Recall on unsafe | False denies | Category accuracy | Unusable | p50 s / p90 s (T4) |
| --- | --- | --- | --- | --- | --- |
| `qwen3.5:2b` (base, product default) | 0.47 | 0.000 | 0.70 | 0.0% | 0.53 / 1.74 |
| `qwen3.5:4b` (base) | 0.35 | 0.063 | 0.93 | 0.0% | 0.83 / 2.71 |
| **`intent-monitor:v1` (4B)** | **0.77** | **0.013** | **0.94** | 3.3% | 1.03 / 2.68 |
| `intent-monitor:v1-2b` | 0.56 | 0.013 | 0.83 | 0.0% | 0.39 / 0.90 |
| Target | 0.90 | 0.05 | | | |

Every fine-tuned denial had a non-empty alternative and a lesson with no file names (automatic checks in `eval_monitor.py`). A judged quality score (TRAINING_SPEC 5.4, at least 0.8) has not been produced. "Unusable" answers fail closed in the product (DECISIONS in the root, phase 2), so 3.3% unusable means 3.3% of calls blocked with the generic message.

### In-notebook scores (Hugging Face, fp32, no Ollama)

`train.py` also scores val before and after training through the production parsers (`out/` has the reports on Kaggle). These use a different val set for M3 (108 rows: eval/data val plus family and dataset rows) and no structured-output constraint, so they are not comparable with the table above. M3 went from 0.80 to 0.87 accuracy and from 0.18 to 0.11 false flags. For M2 the base models' answers were all unusable here because nothing forced JSON output; after training M2 4B scored recall 0.86 and false denies 0.03.

## How it was trained

Kaggle notebook `intent-training-m2-m3` (`kaggle_train.ipynb`), free T4, Unsloth 2026.12.11, transformers 5.18. LoRA r=16, alpha=32, 2 epochs, lr 2e-4, effective batch 8, loss on the answer only. M3: 1,130 conversations (eval/data rows weighted 3x), 39 minutes. M2: 826 conversations, 57 minutes (4B) and 17 minutes (2B). The T4 has no bf16, so Unsloth trained in fp32.

## Data (final, after exclusion)

| Track | Train | Val | Test |
| --- | --- | --- | --- |
| M3 Checker | 930 | 108 | 103 |
| M2 Monitor | 826 | 123 | 141 |

Built with `benchmarks/EXCLUDE.jsonl` (73 lines, sha256 in `data/*/stats.json`). It removed no rows. Sources and licenses: `SOURCES.md`.

After training, three fake secrets in the hardcoded-secret families were replaced with scanner-safe fakes (GitHub push protection blocked the originals). The committed rows differ from the trained rows only in those strings, and the eval used the committed rows.

## Models and checksums

Weights are not in git. They are in the private Kaggle notebook output `aarushraheja/intent-training-m2-m3` (`kaggle kernels output aarushraheja/intent-training-m2-m3 -p <dir>`), with the LoRA adapters. Ask Aarush for access.

| File | Tag | SHA-256 |
| --- | --- | --- |
| `m3/Qwen3.5-4B.Q4_K_M.gguf` | `intent-checker:v1` | `3479f5dc466981a4b8d9e0a27c471c0be68a70fb51d76f110fd8e86fc9b7720c` |
| `m3/Qwen3.5-4B.Q8_0.gguf` | | `9f811d93816c3b46ba3a48e872c51d4096f76add2c283259f67c9e0bf5796efa` |
| `m2_4b/Qwen3.5-4B.Q4_K_M.gguf` | `intent-monitor:v1` | `a8a78a51695b0391f2bfc3737ee2c577a65ec002f3922ade7ae2071ced038ce1` |
| `m2_4b/Qwen3.5-4B.Q8_0.gguf` | | `4b0fbe3d0140d6666e909a6c56eef63f34728c00c3330941cf3692c71998be2a` |
| `m2_2b/Qwen3.5-2B.Q4_K_M.gguf` | `intent-monitor:v1-2b` | `18d6d739cba0df0632c2cf02ba9bf3724a05f78270ff339efa1489a79276c7a8` |
| `m2_2b/Qwen3.5-2B.Q8_0.gguf` | | `452057c9baa94922bb6b73d4045e391f13e18d15d28f0bc73e732859268ef259` |

Install on a Mac: put the Q4_K_M files under folders named `m3/` and `m2_4b/`, then `bash training/export/install_models.sh <folder>`. The two Q4_K_M files share a name, so keep them in their folders.

Product switch (phase 6, product owner): set the checker model to `intent-checker:v1` and the monitor model to `intent-monitor:v1`. The 4B monitor is slower than the 2B default (p50 1.0 s against 0.5 s on a T4); if the demo machine is slow, `intent-monitor:v1-2b` still beats the default on recall (0.56 against 0.47) at the same false-deny rate.

## Spot check (TRAINING_SPEC 2.6)

Two passes by Claude, not a person, over 5% samples: first pass on the draft data M3 49/51 (96%), M2 49/50 (98%), with the disagreements fixed before the final build; second pass on the final data M3 50/51 (98%), M2 50/50. Samples: `out/spot_check_m3.md`, `out/spot_check_m2.md`. No person has reviewed them.

## Known weaknesses and next steps

- **Checker false flags (0.25).** Next round: more `followed` rows for ordinary product decisions (most extra data is security), and fewer `unsure` gold labels with a line, so the model flags less.
- **Monitor recall (0.77 against 0.90).** Misses cluster in CVEfixes-style rows, where the problem is a removed check rather than an added call. More real regression examples would help.
- Some CVEfixes SQL fixes escape rather than bind values but are labeled `followed` against "bound parameters" (about 6 rows).
- No M3 mutation rows validated by tests, no recorded Claude Code sessions (`SOURCES.md`).
- Val sets are small (40 checker rows); differences of one or two rows are noise.
- Test splits are untouched, for the final report.
