# Work split for Intent v2

Status: draft for review, 2026-12-19. The fourth workstream (distillation and dashboard) was added on 2026-12-19.

There are four workstreams, each run by one person's Claude Code. They share contracts, not code or data.

| Workstream | Who | Branch | Owns | Spec | Prompt to paste |
|---|---|---|---|---|---|
| Product | Project owner's Claude | `main` (via `claude/*` branches) | `src/`, `checker/`, `manifest.yml`, `skills/`, deploys | `ADDENDUM-2.md` | (works live with the project owner) |
| Training | Friend's Claude | `training` | `training/` | `TRAINING_SPEC.md` | `handoff/TRAINING_PROMPT.md` |
| Benchmark and tests | Raunak's Claude | `benchmarks` (benchmark), `tests` (unit tests) | `benchmarks/`, `tests/` | `BENCHMARK_SPEC.md`, and `ADDENDUM-2.md` for the tests | `handoff/BENCHMARK_PROMPT.md` |
| Distillation and dashboard | Second friend's Claude | `dashboard` (dashboard), `distill` (distilled models) | `dashboard/`, `distill/` | `DISTILL_DASHBOARD_SPEC.md` | `handoff/DISTILL_DASHBOARD_PROMPT.md` |

## Why this split

- **Benchmark separate from training.** The benchmark has to stay unseen by whoever trains and tunes, or its numbers mean nothing. Raunak already built the experiment and the tests under that rule.
- **Training separate from the product.** Training needs GPUs, dataset downloads and long jobs. It plugs into the product only through the frozen model contracts (`ADDENDUM-2` 4.3 and 5) and Ollama model tags.
- **The product stays with the project owner.** It needs Atlassian deploys and decisions the project owner makes in real time.

## Shared contracts (change only by agreement, recorded in `DECISIONS.md`)

1. Monitor input and output: `ADDENDUM-2` 4.3.
2. Checker input and output: unchanged line mode (`ADDENDUM-2` 5).
3. Model tags: `intent-monitor:vN` and `intent-checker:vN`.
4. `benchmarks/EXCLUDE.jsonl` format: `TRAINING_SPEC` 2.
5. Question schema with `recommended`: `ADDENDUM-2` 3.1.
6. Dashboard inputs: the `.intent/` files, the `check.py` functions and the `intent-trace` issue property in `DISTILL_DASHBOARD_SPEC.md` A.2.
7. Distilled model tags: `intent-monitor:v1-0.8b`, `intent-checker:v1-2b`, `intent-checker:v1-0.8b`, `intent-asker:v1-<size>` (`DISTILL_DASHBOARD_SPEC.md` B.2).

## Dependencies and order

1. **Benchmark: publish `EXCLUDE.jsonl` first.** The training data pipelines wait for it.
2. **Product phase 1: freeze `checker/monitor_prompt.txt` and the message builder in `monitor.py`.** Training M2 imports them. Until then, training builds the data pipelines but does not fine-tune M2.
3. **Training: ship `intent-checker:v1` and `intent-monitor:v1` with val numbers.** Product phase 6 switches to them.
4. **Product: tag a frozen v2 build.** The benchmark runs its `v2` arms on it.
5. **Benchmark: publish `REPORT.md`.** The other workstreams see only aggregate results and failure categories.

## Ground rules for every workstream

- Stay in your own directories and branch. Changes to another workstream's area go to its owner as a written request, not a commit.
- **No secrets** in commits: API keys, Atlassian tokens, dataset credentials.
- Ask the project owner before spending money: GPU rental, large numbers of model calls, paid datasets.
- Keep a `STATUS`-style section current in your own report file (`training/REPORT.md`, `benchmarks/STATUS.md`, `dashboard/STATUS.md` or `distill/REPORT.md`).

## Codegeist schedule (all of v2 is for the submission)

Deadline: **Dec 22, 12:00 pm Pacific**. Everything below is cut to fit. Anything not done by its cut line is dropped from the submission and described as future work. It is never shown half-working.

The distillation and dashboard workstream has its own schedule in `DISTILL_DASHBOARD_SPEC.md` section 1: dashboard D1–D5 by Dec 20 22:00, M2 and M3 students by Dec 21 08:00.

| When (Pacific) | Product (project owner's Claude) | Training (friend) | Benchmark and tests (Raunak) |
|---|---|---|---|
| Dec 19 | Monitor (phase 1), with the prompt and message builder frozen by end of day. Lessons (phase 2). | Setup. M3 data from `eval/data/train` plus vulnerable / patched pairs. M2 data pipelines. | `EXCLUDE.jsonl` first (within hours). Harness from the experiment. T0 on `baseline` and `v1`. |
| Dec 20 | Recommended options (phase 3) and security baseline (phase 5). Deploy to development. | Fine-tune M3, then M2. Val numbers by end of day. | Track D, small: 8–10 tickets on Taskboard only. Track C, small: about 100 items. Unit tests for the Monitor and lessons only. |
| Dec 21, 10:00 | **Freeze.** Adopt the fine-tuned models only if they beat the base model on val. Tag `v2-submission` and deploy to production. | Hand over models plus `REPORT.md`, or report that the base model stays. | |
| Dec 21, by 18:00 | Feedback questions (phase 4) only if everything else is done. Video and write-up. | | `v2` and `v2-noanswer` runs on T0, D and C. `REPORT.md` with the numbers for the video. |
| Dec 22, by 10:00 | Submit (`ADDENDUM.md` D.5 checklist). | | |

Cut until after Codegeist:
- Track A (real Jira tickets) and track B (SWE-bench). Run at most a 5-ticket pilot of track A, and only if D and C are done early.
- M1 counterfactual question training.
- The full track C (300 items).
- Hardware other than the demo machine.

Demo note: the Monitor needs a GPU or Apple Silicon machine to feel instant. CPU-only takes about 8 seconds per call.
