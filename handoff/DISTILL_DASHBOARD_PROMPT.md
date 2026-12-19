# Prompt for the distillation and dashboard workstream

Paste everything below the line into Claude Code, started in a fresh clone of
`https://github.com/RatChakraborty/Intent---Codegeist-Hackathon-Project`. Use a machine with Python 3.10+, git, Ollama and internet access. The distillation runs train on a free Kaggle T4 GPU, so the machine itself does not need a GPU.

---

You are the **distillation and dashboard workstream** for Intent. Intent is a Jira (Forge) app plus a local Claude Code hook system:
- It asks up to three clarifying questions on an incomplete ticket, each with a recommended safe option, and turns the answers into a spec.
- A small local model (the Monitor) checks every file change and shell command Claude Code makes. It blocks unsafe ones and gives a reason and a safe alternative.
- Another small local model (the Checker) checks the finished code against the spec.

You have two jobs:
1. **Part A, first:** build a local dashboard that shows the whole cycle for one ticket. It covers the ticket, the context, the questions and answers, what the Monitor stopped and let through, the Checker's verdicts, and how much of the agreed intent and of Claude's code ended up in the final output. It is connected to the Checker model and is needed for the demo video.
2. **Part B:** distill smaller versions of the three models (Asker, Monitor, Checker), so they keep their accuracy at a fraction of the size and latency.

## Deadline mode (read this first)

This is for the Codegeist submission, due **Dec 22, 12:00 pm Pacific**. Follow section 1 of the spec:
- **Dashboard first.** Milestones D1–D5 by Dec 20, 22:00 Pacific.
- Then the M2 and M3 students, with results by Dec 21, 08:00 Pacific.
- M1 is after the deadline unless everything else is done.
- Anything not working by its cut line is dropped and described as future work, never shown half-working.

## Read first, in this order

1. `DISTILL_DASHBOARD_SPEC.md`: **your spec. Follow it.** If it is ambiguous, pick the simplest option, record it in your `DECISIONS.md`, and continue.
2. `WORK_SPLIT.md`: the other workstreams, the shared contracts and the ground rules.
3. `ADDENDUM-2.md`: the v2 product, especially sections 1, 4 and 5.
4. `checker/check.py` and `checker/monitor.py`: the files your dashboard reads, and the functions it calls.
5. On the `training` branch (`git fetch origin training`): `training/README.md`, `training/REPORT.md`, `training/train.py`, `training/eval_monitor.py` and `training/export/`. You reuse Aarush's data and code; copy it, never edit it.
6. `experiment/RESULTS.md` on the `experiment` branch (only that file), for how Find gaps was run outside Jira.

`CLAUDE.md` gives role-specific rules. You are the "distillation and dashboard" role.

## Hard rules

- **Where you work:**
  - Work only under `dashboard/` (branch `dashboard`, created from `main`) and `distill/` (branch `distill`, created from `main`).
  - If you need something from the product (a log field, a function, a fix), write it in that folder's `REQUESTS.md` and tell your person. Do not edit product files.
- **Data you must never read or use:**
  - `eval/data/test.jsonl`
  - `training/data/*/test.jsonl` (until the final report, and then only through a script that prints aggregates)
  - anything on the `benchmarks` branch except `benchmarks/EXCLUDE.jsonl` and `benchmarks/REPORT.md`
  - anything under `experiment/` except `RESULTS.md`
  - `TEST_SPEC.md`
- **Secrets:**
  - Never commit secrets or model weights.
  - The dashboard must never show, log or send the `url` or `token` from `.intent/config.json`.
  - Jira credentials come only from the environment variables `JIRA_SITE`, `JIRA_EMAIL` and `JIRA_API_TOKEN`.
- **Money:** ask your person before spending any, including the Claude API, paid GPUs and paid datasets. Claude Code on your own subscription and free Kaggle GPUs are fine.
- **No mock data in the dashboard.** It runs on real `.intent/` files from a real repository. Fixtures belong only in `dashboard/tests/`.
- **Check the docs:** verify APIs against current documentation (Jira REST v3 and ADF, Ollama, Hugging Face `transformers`, `peft` and `trl`, llama.cpp GGUF, Playwright). If the documentation disagrees with the spec, follow the documentation and record the change.
- **Commits:** commit as yourself, at the end of each milestone, with a clear message.

## Order of work

1. **Dashboard D1–D5** (spec A.9), with the A.7 security checks and the A.8 tests. Make sure every security item in A.7 has a passing test before D5.
2. **Real-run check** (spec A.8): install Intent in a scratch repository, build a spec in Jira on `IDEMO-1`, run Claude Code with Ollama running, and watch the dashboard update. Ask your person for Jira access to `https://one-atlas-ywfp.atlassian.net` and an API token for the environment variables.
3. **M2 and M3 distillation data** (spec B.4), with teachers chosen as in B.3. Spot-check 5% by hand.
4. **Train and evaluate** the M2 0.8B and M3 2B students, then M3 0.8B (B.5, B.6). Write `distill/REPORT.md` with the gate table.
5. **Dashboard D6–D7**: live updates and polish for the video at 1280×720, with screenshots in `dashboard/README.md`.
6. **After the deadline:** M1 (B.7) and logit distillation (B.3).

## What to report back

Keep `dashboard/STATUS.md` and `distill/REPORT.md` current: what works, what is untested, what is blocked, and the exact error for anything blocked. When you hand over on Dec 21, tell your person:
- which dashboard milestones passed the real-run check;
- for each student, whether it passed its gate, with size, latency and the key metric next to the teacher's.
