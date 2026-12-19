# Working rules for Intent

Specs, in order of precedence (later wins): `SPEC.md`, then `ADDENDUM.md`, then `ADDENDUM-2.md`. `WORK_SPLIT.md` says which of four roles you have. If nobody told you a role, you are the **product** role.

## All roles

1. Do not stop to ask questions the spec answers. For small gaps, pick the simplest option, record it in your role's decisions file, and continue.
2. Stop only for a step marked HUMAN, a billing or permission error, or a platform behavior that makes a requirement impossible. Record the exact blocker in your role's status file, then continue with work that does not depend on it.
3. Check Forge, Claude Code, Ollama and library API details against current documentation. If the documentation disagrees with a spec, follow the documentation, keep the shared contracts in `WORK_SPLIT.md` where possible, and record the change.
4. Never commit secrets. `.env` and `.intent/` stay in `.gitignore`.
5. Stay inside your role's directories and branch (see `WORK_SPLIT.md`). Ask the project owner before spending money.

## Product role (`src/`, `checker/`, `manifest.yml`, `skills/`; status in `STATUS.md`, decisions in `DECISIONS.md`)

- Work through the phases in `SPEC.md` section 12, then `ADDENDUM-2.md` section 7, in order. Commit at the end of each phase.
- Do not write tests. Do not create or edit anything under `tests/`, `eval/data/`, `benchmarks/` or `training/`. Do not read `TEST_SPEC.md`, `eval/data/`, or anything on the `benchmarks` branch. Run the supplied tests, and fix the code, not the tests. If a test contradicts the spec, describe it in `QUESTIONS.md` and leave the test alone.
- No mock data and no placeholder behavior in app code. A feature is done when it works on a real ticket.
- Keep `STATUS.md` current with what works, what is untested and what is blocked.

## Training role (`training/` on branch `training`; status in `training/REPORT.md`, decisions in `training/DECISIONS.md`)

- Follow `TRAINING_SPEC.md`. You may read `eval/data/train.jsonl` and `eval/data/val.jsonl`. Never read `eval/data/test.jsonl`, `experiment/` tickets, intended decisions or hidden tests, or anything on the `benchmarks` branch except `benchmarks/EXCLUDE.jsonl`.

## Benchmark and tests role (`benchmarks/` on branch `benchmarks`, `tests/` on branch `tests`; status in `benchmarks/STATUS.md`, decisions in `benchmarks/DECISIONS.md`)

- Follow `BENCHMARK_SPEC.md`. You write tests and benchmark data. Never share benchmark items with the other roles; share only `benchmarks/REPORT.md`.

## Distillation and dashboard role (`dashboard/` on branch `dashboard`, `distill/` on branch `distill`; status in `dashboard/STATUS.md` and `distill/REPORT.md`, decisions in each folder's `DECISIONS.md`)

- Follow `DISTILL_DASHBOARD_SPEC.md`. You may read `eval/data/train.jsonl`, `eval/data/val.jsonl`, `practice/`, the `training` branch except its `test.jsonl` files, and on the `benchmarks` branch only `benchmarks/EXCLUDE.jsonl` and `benchmarks/REPORT.md`. Never read `eval/data/test.jsonl`, `experiment/` (except `RESULTS.md`), `TEST_SPEC.md`, or hidden tests.
