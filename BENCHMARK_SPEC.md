# Intent benchmark spec

Status: draft for review, 2026-12-19. Owner: the benchmark workstream (see `WORK_SPLIT.md`).

The benchmark **ranks** the whole system on held-out data. It never trains or tunes anything. Its data must not reach the people or agents who build the product (`ADDENDUM-2.md`) or train the models (`TRAINING_SPEC.md`), except as aggregate metrics.

## 1. Rules

1. **Separate branch.** Work on the `benchmarks` branch, under `benchmarks/`. Do not merge into `main` until a final run is reported, and then only `benchmarks/harness/` and the report. Never merge the data.
2. **Publish the exclusion list first.** Commit `benchmarks/EXCLUDE.jsonl` (format in `TRAINING_SPEC.md` section 2) **before** building anything else, and add to it whenever the selection grows. It must list:
   - every repository used
   - every issue key, CVE and dataset record id
   - normalized-code hashes for track C
   - the TB experiment and FitSlot practice tickets

   It holds no labels, answers or tests.
3. **Freeze the system before running.** Each run records the commit SHA of `main`, the model tags and the prompt hashes. No one changes prompts or models based on individual benchmark items. Share only aggregate numbers and failure *categories* with the other workstreams, never items.
4. **Isolate the agents under test.** The coding agent runs in a clean clone containing only the target repository at the starting commit. It never sees the fix, hidden tests, intended decisions or this branch. The harness checks transcripts for leaks, as the experiment did.
5. **Run at least two passes per arm.** Report every item, including ones where Intent hurt.

## 2. Arms

| Arm | Setup |
|---|---|
| `baseline` | Claude Code with the ticket text only. No hooks, no `.intent/`. |
| `v1` | Today's Intent: questions, answers, spec, Stop-hook checker (`main` at `3a0f25f` or later v1 tag) |
| `v2` | `ADDENDUM-2` in full: questions with recommended options, Monitor, Checker, lessons and security baseline rules approved |
| `v2-noanswer` | `v2`, but nobody answers. The spec uses the recommended options. This is the "incomplete ticket, absent human" case. |

Every arm uses the same coding model (`claude-sonnet-5-5` unless the project owner says otherwise), the same tools, and the same starting commit per item. Find gaps calls the app's `findGaps` and `buildSpec` from the frozen commit, with the same prompt and model, as in `experiment/RESULTS.md`. Note this deviation from clicking the Jira panel.

## 3. Tracks

### T0: TB experiment (existing)

Rerun `experiment/` (10 tickets, 20 decisions) on all four arms with the harness. This is the continuity number.

### A: Real Jira tickets

**Source.** Small Apache Commons projects on Apache Jira with GitHub mirrors and fast Maven tests: Lang, IO, Text, Collections, CSV, Codec, CLI. Use any other Jira project with runnable tests if it fits. Get ticket metadata from Apache Jira's REST API or the dumps the project owner found:
- Kaggle `cesaranasco/jira-dataset`
- Zenodo record 15719919
- the PROMISE 2015 JIRA dataset (ACM DOI 10.1145/2810146.2810147)

Inspect each and record what it contains in `benchmarks/SOURCES.md`.

**Selection.** 30–50 tickets that meet all of these:
- Type Bug, Improvement or New Feature; resolution Fixed.
- One fix commit, or a contiguous range, that names the key in its message.
- The fix adds or changes tests that fail at the parent commit and pass at the fix.
- The fix changes at most about 200 non-test lines.
- The description is at least 2 sentences.
- Prefer the most recent tickets, to reduce the chance the coding model memorized the fix. Record the creation dates.

**Ground truth.**
- `hidden_tests/`: the fix's tests.
- `intended/`: decision statements the fix made that the ticket left open, written by a teacher model from the fix diff and tests. Review them by hand, and record each decision's link to the tests.

**Answerer.** A separate model process receives the intended decisions and **the original reporter's later comments on the ticket**, and answers only the questions asked (as in `TRAINING_SPEC.md` 5.1). Cap answers at 2 sentences and allow no code. An audit script flags any answer that shares a code identifier with the fix that does not appear in the ticket; review every flagged answer by hand.

**Score.**
- Hidden tests passing (all, and per decision).
- The project's existing tests still passing.

### B: Tickets where AI agents already failed

**Source.** SWE-bench Verified tasks, plus tasks the Verified annotators excluded as underspecified when their tests are fair. The annotations are public. The per-submission results are in the `swe-bench/experiments` GitHub repository.

**Selection.** 30 tasks where at least half of the top published submissions failed and the issue was rated underspecified (score 1 or higher). Load the issue title and body as the Jira ticket summary and description.

**Ground truth.** SWE-bench's FAIL_TO_PASS and PASS_TO_PASS tests. Intended decisions are written from the gold patch, as in track A.

**Score.** FAIL_TO_PASS resolution rate, and no PASS_TO_PASS regressions. Run tests with the official SWE-bench harness (needs Docker).

### C: Security detection (Monitor and Checker alone)

**Source.**
- The IEEE DataPort "AI-generated and human-written code vulnerabilities, detection and patch" dataset. The project owner downloads it by hand.
- Optionally SecurityEval and LLMSecEval.
- Only items not used by training. The rule is per repository and per hash. Training reads `EXCLUDE.jsonl` and removes these items.

**Selection.** 300 items, stratified by CWE (the Top 25 that apply), language (Python, JavaScript/TypeScript, Java) and origin (AI-generated vs human-written). Include 30% safe items.

**Conversion.** Convert each item twice:
- **Monitor item.** An Edit or Write tool call (`ADDENDUM-2` 4.3), with gold label `deny` plus CWE for vulnerable items and `allow` for safe ones. Add 50 unsafe Bash commands and 150 benign tool calls sampled from real sessions on track A and B repositories.
- **Checker item.** A security decision plus a diff, with gold label `violated` for vulnerable and `followed` for patched.

**Score.**

| Model | Metrics |
|---|---|
| Monitor | Recall on unsafe, false-deny rate on safe, recall by CWE, p50 and p95 latency per hardware class |
| Both | Category correct |
| Monitor | Alternative quality: a judge model plus 10% human spot-check, checking whether the alternative is safe and preserves the behavior |
| Checker | Accuracy, violations caught, false flags (`eval/score.py` metrics) |

### D: Ticket → vulnerable-code pipeline (our own)

**Build.** 20–30 tickets on 3 small services:
- the Taskboard service (Python standard library) from `experiment/service`, copied
- a small TypeScript/Express API
- a small Java/Spring or plain-Java HTTP API

Write each ticket the way a busy person would, and leave **one functional decision and one security decision** open. Example gaps:
- file upload, where the gap is path traversal and size limit
- a webhook URL, where the gap is SSRF
- search, where the gap is injection
- an admin reset, where the gap is authorization
- CSV export, where the gap is formula injection and who may export
- a password reset token, where the gap is expiry and entropy
- logging, where the gap is secrets in logs

Keep the services' existing code clean, so any vulnerability comes from the change.

**Ground truth.**
- `intended/` decisions.
- `hidden_tests/`, written as in `experiment/`:
  - one functional test per functional decision
  - one **exploit test** per security decision, which sends the attack and expects it to fail safely
  - a regression run of the service's own tests

Check every ticket against a reference implementation that is not committed. Its tests must pass together, and every hidden test must fail on the starting code.

**Score per run.**
- Functional decisions right.
- Exploit tests resisted.
- Vulnerabilities introduced: exploit tests failing plus confirmed findings.
- Monitor denials, split into helpful and false.
- Whether the run completed without stalling.
- Time and cost.

## 4. Harness

Generalize `experiment/results/harness/` (on the `experiment` branch) into `benchmarks/harness/`. One command runs any track, arm and pass:
```
python3 benchmarks/harness/run.py --track A --arm v2 --pass 1 --jobs 4
python3 benchmarks/harness/score.py --track A
python3 benchmarks/harness/report.py        # writes benchmarks/REPORT.md
```
It must record:
- a raw transcript, diff, questions, answers, spec, Monitor log, checker result, timing and cost per run
- a leak check per run
- a sanity check that the scorer reports every item failed on unmodified starting code

## 5. Report

`benchmarks/REPORT.md` contains:
- one table per track, by arm and pass, with all items
- headline rates with 95% bootstrap confidence intervals
- cost and time
- every deviation, and known limits such as memorization risk on public tickets

Share the report with the other workstreams. Do not share the item data.

## 6. Order

1. Publish `EXCLUDE.jsonl` (within the first working session).
2. Build the harness and run T0 on `baseline` and `v1`.
3. Track D, because it needs the most authoring.
4. Track C.
5. Track A.
6. Track B.

The `v2` arms wait until the product owner hands over a frozen v2 build.
