# Work split for Intent v2

Status: draft for review, 2026-12-19.

There are three workstreams, each run by one person's Claude Code. They share contracts, not code or data.

| Workstream | Who | Branch | Owns | Spec | Prompt to paste |
|---|---|---|---|---|---|
| Product | Project owner's Claude | `main` (via `claude/*` branches) | `src/`, `checker/`, `manifest.yml`, `skills/`, deploys | `ADDENDUM-2.md` | (works live with the project owner) |
| Training | Friend's Claude | `training` | `training/` | `TRAINING_SPEC.md` | `handoff/TRAINING_PROMPT.md` |
| Benchmark and tests | Raunak's Claude | `benchmarks` (benchmark), `tests` (unit tests) | `benchmarks/`, `tests/` | `BENCHMARK_SPEC.md`, and `ADDENDUM-2.md` for the tests | `handoff/BENCHMARK_PROMPT.md` |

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
- Keep a `STATUS`-style section current in your own report file (`training/REPORT.md` or `benchmarks/STATUS.md`).

## Open question for the project owner

The Codegeist deadline is Dec 22, 12:00 pm Pacific. Submission comes first:
- Tag the current `main` as `codegeist-submission`.
- v2 work happens on branches and does not touch the submitted build until after the deadline, unless the project owner decides otherwise.
