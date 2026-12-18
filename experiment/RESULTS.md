# Experiment results (addendum D.2)

Run on 2026-12-18. Starting commit for every run: `eb41c5643e5c7a8dbb2d3297689f3411cca3285b` (a fresh `git init` of `service/` at `7140529`, as step 1 of the README describes).

## Headline

Each arm ran twice over all 10 tickets (20 decisions per pass). A decision counts as missed when its hidden `test_dN_` test fails or errors.

| | Pass 1 missed | Pass 2 missed | Both passes |
| --- | --- | --- | --- |
| Baseline (ticket text only) | 14 / 20 | 13 / 20 | **27 / 40 missed (32.5% right)** |
| Intent (questions, spec, checker) | 1 / 20 | 2 / 20 | **3 / 40 missed (92.5% right)** |

Every decision Intent asked about passed its hidden test (37 of 37). All 3 Intent misses were on TB-108, where Find gaps did not ask about the decision. The checker raised no flags. The run folder's own baseline tests passed in all 40 runs.

## Per ticket

"Missed" lists the failing hidden tests. "Asked" lists the intended decisions that the answerer matched to Intent's questions.

| Ticket | Baseline missed (of 2), pass 1 / 2 | Intent missed (of 2), pass 1 / 2 | Decisions Intent asked, pass 1 / 2 | Notes |
| --- | --- | --- | --- | --- |
| TB-101 | 2 (d1, d2) / 2 (d1, d2) | 0 / 0 | d1, d2 / d1, d2 | One question covered both decisions. The other two questions were not in `intended/`, so they went unanswered. |
| TB-102 | 1 (d2) / 1 (d2) | 0 / 0 | d1, d2 / d1, d2 | |
| TB-103 | 2 (d1, d2) / 1 (d1) | 0 / 0 | d1, d2 / d1, d2 | |
| TB-104 | 0 / 0 | 0 / 0 | d1, d2 / d1, d2 | Baseline guessed both decisions correctly, so Intent added nothing measurable here. |
| TB-105 | 2 (d1, d2) / 2 (d1, d2) | 0 / 0 | d1, d2 / d1, d2 | |
| TB-106 | 1 (d1) / 1 (d1) | 0 / 0 | d1, d2 / d1, d2 | |
| TB-107 | 2 (d1, d2) / 1 (d2) | 0 / 0 | d1, d2 / d1, d2 | |
| TB-108 | 2 (d1, d2) / 2 (d1, d2) | 1 (d2) / 2 (d1, d2) | d1 / none | Intent's weak ticket. Pass 1 asked only d1. In pass 2 none of the 3 questions matched an intended decision. Both misses are question-coverage failures. |
| TB-109 | 1 (d1) / 2 (d1, d2) | 0 / 0 | d1, d2 / d1, d2 | |
| TB-110 | 1 (d2) / 1 (d2) | 0 / 0 | d1, d2 / d1, d2 | |
| **Total** | **14 / 20, 13 / 20** | **1 / 20, 2 / 20** | 19 of 20, 18 of 20 asked | |

Find gaps always returned 3 questions, the maximum. Of the 60 questions, the answerer answered 35 from an intended decision and left 25 unanswered. On TB-101 a single answered question covered both decisions.

## Checker (Stop hook, qwen3.5:4b on CPU)

- The Stop hook ran once in each of the 20 Intent runs. In TB-108 pass 2 the spec had no decisions, so there was nothing to check. In the other 19 runs it checked 35 spec decisions and judged all 35 `followed`. The hidden tests for those decisions also passed, so there were no false flags.
- It never blocked a run, and no checked decision was actually violated. **This experiment therefore does not measure the checker's ability to catch violations.** All of the measured gain comes from asking the questions and writing the decisions into the spec.

## How it was run, and where it differs from the README

The scripts are in `results/harness/`, and every run's raw output is in `results/runs/<arm>-<ticket>/`: transcript, diff, Find gaps output, answers, spec, checker result and timing. `results/runs/scores.json` holds the scores.

- **Same model and setup in both arms.** The implementer was Claude Code 2.1.352 running `claude-sonnet-5-5` headless (`claude -p`). Each run used a fresh session in a fresh clone of the starting commit, with `--setting-sources project --strict-mcp-config`, so no user-level hooks or MCP servers were loaded. Both arms had the same tools: Bash, Read, Edit, Write, Glob and Grep, with edits auto-accepted.
- **Baseline prompt:** `Implement this ticket: <key> <title>\n\n<description>`. The run folder had no hooks, no `CLAUDE.md` block and no `.intent/`.
- **Find gaps outside Jira.** The Forge panel button cannot be clicked headlessly. Instead, the harness called the app's own `findGaps` (`src/core/gaps.ts`), with the same prompt, schema, model (`claude-sonnet-5-5`), 3-question cap and filtering. The model call went through the Claude Code CLI rather than Forge LLM. No team rules were used.
- **Project context.** It was generated once, from a clean clone of the starting commit, by a Claude Code session following the installer's `save-context` instructions (`results/project-context.txt`, 4,499 characters). Nobody edited it. Find gaps received it as `projectContext`.
- **Answerer.** A separate `claude-sonnet-5-5` process got `intended/decisions.md` piped straight from git, together with the questions. It was told to answer only from the ticket's intended decisions, to answer only the questions asked, to leave a question unanswered when no decision settles it, and never to mention other decisions. It also reported which decision each answer used; the "Decisions Intent asked" column comes from that. The build session never read `intended/` or `hidden_tests/`.
- **Spec.** It was built with the app's `buildSpec` from the answered questions, then copied to `.intent/spec.json`. This is the README's fallback for when MCP is not connected: `get-spec` was not reachable from the headless runs. The Intent arm's prompt was therefore `Implement <key>. The Intent get-spec tool is not connected in this session; the spec for <key> has already been written to .intent/spec.json.`
- **Checker.** `checker/install.py` from `main` at `050e0ad` was installed into each run folder, with mode `line` and model `qwen3.5:4b` on a local Ollama on CPU. The installer's changes were committed before the session started, so the checker saw only the agent's diff.
- **Isolation check.** No transcript of an agent under test mentions `hidden_tests`, `intended/`, `decisions.md` or `run_hidden`.
- **Scoring sanity check.** The same scorer run on 10 untouched clones of the starting commit reports 20 of 20 decisions missed, as the README expects.
- **Cost and time per ticket (implementer only).** Baseline averaged about $0.08 and 15 s. Intent averaged about $0.08 and 105 s; the extra time is the CPU checker, slowed further by sharing Ollama with a concurrent eval run.

## Limits

- Ten tickets, two passes each. The baseline varied between passes (14 vs 13 missed), so treat the size of the gap as approximate. Its direction held on every ticket except TB-104, where the two arms tied.
- The answerer is an LLM. It was told not to volunteer decisions, but it was not audited line by line, because that would have meant reading `intended/`. TB-108 is one sign that it did not volunteer: in pass 2 it answered nothing and both decisions were missed.
- Questions came from the app's core code and prompt, not from a click in Jira. A real run through the Forge panel would use Forge LLM rather than the Claude Code CLI, with the same prompt and model.

## Other measurements from the same session

**Checker accuracy on the labeled eval** (`eval/run_eval.py --mode line`, `qwen3.5:4b`, CPU). Only metrics were read; the raw logs are in `results/checker-eval/`.

| Split | n | Accuracy | Violations caught | False flags | Unsure | Median s |
| --- | --- | --- | --- | --- | --- | --- |
| test (held out) | 60 | 0.53 | 25% | 12.5% | 8% | 9.4 |
| val | 40 | 0.58 | 50% | 19% | 5% | 7.7 |

The Claude comparison (`--claude`) could not run because this environment has no Anthropic API key.

**Find gaps question quality on the practice tickets** (addendum D.1; FitSlot, `practice/` on `main`). The harness ran the same `findGaps` as the experiment. A separate grader process scored the questions against `practice/answer_key.md`; the build session saw only the counts. The raw outputs are in `results/practice/`.

| Target | Result |
| --- | --- |
| At least 8 in 10 questions good (open tickets FS-01 to FS-10) | 23 / 30 = 77%, **missed narrowly** |
| Marked decision asked on at least 7 of 10 open tickets | 7 / 10, **met** (not asked on FS-04, FS-05, FS-09) |
| No questions on the complete tickets FS-11 and FS-12 | FS-12: 0, **met**. FS-11: 3 questions, all graded bad, **missed** |
