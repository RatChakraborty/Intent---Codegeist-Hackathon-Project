# Distillation report

Status as of 2026-12-20. Scores are from the training runs (`distill/out/*_report.json`): Hugging Face scoring through the production parsers, on val. They were not yet measured through the Ollama production path, so they are not directly comparable with `training/REPORT.md`'s production-path table.

## M2 Monitor (123 val rows), student Qwen3.5-0.8B

| Model | Recall | False denies | Category accuracy | Unusable |
|---|---|---|---|---|
| 0.8B base | 0.000 | 0.000 | 0.000 | 1.000 |
| 0.8B, gold labels only (826 rows, 3 epochs) | 0.791 | 0.050 | 0.765 | 0.000 |
| 0.8B, distilled (3,170 rows, 3 epochs) | 0.744 | 0.038 | 0.906 | 0.000 |
| Gate (B.6) | ≥ teacher − 0.03 | ≤ 0.05 | ≥ teacher − 0.05 | ≤ 0.01 |

Teacher `intent-monitor:v1`, scored the same way: recall 0.86, false denies 0.03. **No M2 student passes** (recall).

## M3 Checker (108 val rows)

| Model | Accuracy | Violations caught | False flags |
|---|---|---|---|
| 0.8B base | 0.481 | 1.000 | 0.978 |
| 0.8B distilled, 3 epochs | 0.657 | 0.442 | 0.111 |
| 0.8B distilled, 1 epoch | 0.759 | 0.750 | 0.156 |
| 2B base | 0.620 | 0.404 | 0.000 |
| 2B distilled, 3 epochs | 0.806 | 0.654 | 0.044 |
| Gate (B.6) | ≥ teacher − 0.03 | ≥ teacher − 0.05 | ≤ teacher + 0.03 |

Teacher `intent-checker:v1`, scored the same way: accuracy 0.87, false flags 0.11. The 4B base: accuracy 0.80, false flags 0.18. **No M3 student passes.** The 2B student comes closest: it matches the 4B base on accuracy at half the size, with far fewer false flags.

## Recommendation

Keep Aarush Raheja's fine-tuned models (`intent-checker:v1`, `intent-monitor:v1` / `v1-2b`) for the Codegeist submission. Distillation continues after the deadline:
- logit distillation at full scale (only a 24-row smoke test has run);
- GGUF export;
- production-path evaluation of the 2B Checker student.

Weights (LoRA and merged) are on the Modal volume `intent-distill`. No GGUF files were built.

<!-- benchmark-handoff
status: ready
monitor: none
checker: none
download: none (no student passed its gate; the benchmark uses the fine-tuned teacher models)
-->
