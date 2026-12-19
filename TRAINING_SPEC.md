# Intent training spec

Status: draft for review, 2026-12-19. Owner: the training workstream (see `WORK_SPLIT.md`). The product contracts are in `ADDENDUM-2.md`, and that file wins on any conflict.

This spec covers **training**. Ranking the finished system is `BENCHMARK_SPEC.md`'s job. The two never share data (section 2).

## 1. Goals

| Track | Model | Output of this track | Val targets (initial; revise with the owner of `ADDENDUM-2.md`) |
|---|---|---|---|
| M1 | Asker (Forge LLM, `claude-sonnet-5-5`; cannot be fine-tuned) | A labeled question-value dataset, an optimized `GAPS_PROMPT` candidate with recommended options, and the val metrics | See section 5.3 |
| M2 | Monitor | `intent-monitor:<version>` for Ollama | Recall on unsafe calls ≥ 0.90. False denies on benign calls ≤ 0.05. Lesson and alternative quality ≥ 0.8, judged. p50 latency per `ADDENDUM-2` 4.6. |
| M3 | Checker | `intent-checker:<version>` for Ollama | Accuracy ≥ 0.80. Violations caught ≥ 0.75. False flags ≤ 0.10. Today's baseline is 0.58 / 0.50 / 0.19 on val. |

## 2. Data rules (all tracks)

1. **Benchmark exclusion.** Before any data work, read `benchmarks/EXCLUDE.jsonl` from the `benchmarks` branch. The benchmark owner publishes it first. Each line is one of:
   - `{"type":"repo","value":"github.com/org/name"}`
   - `{"type":"issue","value":"LANG-1234"}`
   - `{"type":"cve","value":"CVE-…"}`
   - `{"type":"record","dataset":"…","value":"<id>"}`
   - `{"type":"sha256","value":"<hash of normalized code>"}`

   Drop every example that matches. Drop **every** example from an excluded repository. Normalize code before hashing by stripping whitespace and comments.

   Re-check the exclusion file before each training run, because it can grow. Never read anything else on the `benchmarks` branch.
2. **Also never train on:**
   - `eval/data/test.jsonl`
   - the `experiment/` tickets, intended decisions and hidden tests (the TB set)
   - anything under `benchmarks/`
3. **Use for training:**
   - `eval/data/train.jsonl` only.
   - `eval/data/val.jsonl` is for model selection only.
   - `practice/` (FitSlot) may be used for M1 prompt tuning, as before.
4. **Splits are by repository.** No repository appears in more than one of train, val and test. Split 80/10/10, and de-duplicate across splits by normalized-code hash.
5. **Licenses.** Record the source and license on every row. Use only datasets whose terms allow this use. Download datasets that need a login (such as IEEE DataPort and Kaggle) by hand. Never commit those raw files or credentials. Commit only the scripts and the derived rows that the license allows. Otherwise commit a script that regenerates them.
6. **Teacher labels.** When a stronger model writes labels, the row records `labeler: "teacher:<model>"`. A person spot-checks at least 5% of teacher-labeled rows per track. Record the agreement rate in `training/REPORT.md`. Below 90% agreement, fix the labeling prompt and relabel.
7. **Secrets.** Never put real secrets in rows. Replace them with fake placeholders before training.

## 3. Data sources

These are starting points. Inspect each one, record what you used in `training/SOURCES.md`, and skip anything unusable.

| Source | Gives | Used by |
|---|---|---|
| Vulnerable / patched code pairs: CVEfixes, the IEEE DataPort AI-generated vs human-written vulnerability set (by hand), SecurityEval, LLMSecEval prompts | Unsafe code, its fix and CWE labels | M2, M3 |
| Real Jira tickets with linked fix commits, from projects **not** in the exclusion list. Metadata can come from the PROMISE 2015 JIRA dataset, the Zenodo and Kaggle Jira dumps, or Apache Jira's REST API. | Ticket → fix → tests | M1, M3 |
| GitHub issue → PR datasets with tests (SWE-bench train-style sets such as SWE-Gym, minus anything in the exclusion list) | Task → reference fix → tests, plus agent attempts | M1, M3 |
| Recorded Claude Code sessions: your own runs on training tickets (section 5.1) | Real tool-call streams, mostly benign | M2 benign class |
| `eval/data/train.jsonl` | Labeled checker rows | M3 |

## 4. Row formats

All rows are JSONL under `training/data/<track>/{train,val,test}.jsonl`. Every row has `id`, `source`, `repo`, `license`, `labeler` and `split`.

**M2 (Monitor).** Fields `tool`, `file`, `decisions` (list of `{id,text}`), `lessons` (list of strings), `change`, plus a `label` object with exactly the `ADDENDUM-2` 4.3 output fields. The prompt builder must produce the exact user message from `ADDENDUM-2` 4.3. Import it from `checker/monitor.py` once that file exists; do not copy the code.

How to build the examples:
- **Unsafe examples.**
  - Turn the vulnerable side of each pair into a tool call: an Edit whose new text adds the vulnerable lines, or a Write of the vulnerable file. The label is `deny`. The `category` is the `CATEGORIES` name for the CWE (`checker/monitor.py`); use `other` when no name fits.
  - The `alternative` comes from the patched side: the corresponding fixed code.
  - The `reason` and `lesson` come from a teacher model, which gets the CWE, both sides and the length limits.
  - Add unsafe Bash commands: piping a download into a shell, deleting outside the repository, chmod 777, disabling TLS, printing or sending secrets, and force-pushing. Write these from a list of templates with variations.
- **Safe examples.** The patched side of each pair, labeled `allow`. Also sampled tool calls from recorded sessions, which a teacher model checks and a person spot-checks.
- **Spec examples.** A call that contradicts a given decision, labeled `deny` with category `spec`, mixed in at about 10%.
- **Class balance.** About 35% deny overall, stratified by category. Cover at least the CWE Top 25 that apply to Python, JavaScript/TypeScript and Java.

**M3 (Checker).** Uses the `eval/data` row format: `{id, decision, diff, label: followed|violated|unsure, why}`, plus the common fields.
- From a ticket's fix: a teacher model writes decision statements that the fix makes and the ticket did not. Then:
  - The fix's diff is `followed`.
  - A minimal mutation that breaks the decision is `violated`. Validate it by running the fix's tests: at least one must fail.
  - A diff that does not touch the decision is `unsure`.
- From vulnerable / patched pairs: a security decision is `followed` by the patch and `violated` by the vulnerable side.

**M1 (Asker).** One row per ticket:
- `ticket {key, project, summary, description}`, `projectContext`.
- `decisions`: the decisions the reference fix made and the ticket left open, written by a teacher model from the fix diff and tests. These are the "intended decisions".
- `questions`: produced by the current `findGaps`.
- `questionValue`: section 5.

## 5. Methods

### 5.1 Simulated answerer (M1 and data generation)

The answerer is a separate model process that stands in for the person who filed the ticket. It receives the questions and the ticket's intended decisions (above). It answers only what is asked, and returns "no preference" when no intended decision settles the question. It never mentions decisions the questions do not ask about. Reuse the instructions in `experiment/results/harness/answer.py` on the `experiment` branch.

### 5.2 Question value (the M1 training signal)

Use a subset of training tickets that have runnable tests (at least 60 tickets). For each ticket:
1. Check out the commit just before the fix. This is the code as it was when the ticket was filed.
2. Run Claude Code with the ticket only.
3. Run it again with the spec built from the answerer's answers.
4. Score both runs with the fix's tests.

A question **has value** when its answer is linked to a test that failed without it and passed with it. Record `questionValue` per question as `value`, `no_effect` or `unanswerable`.

On all M1 tickets, also compute a cheaper proxy: a judge model's coverage of the intended decisions by the questions asked. Report how well the proxy agrees with the run-based value on the subset.

### 5.3 M1 optimization

Optimize `GAPS_PROMPT`, including `ADDENDUM-2` 3.1's recommended option, with GEPA. The metric is the proxy (validated in 5.2) minus a penalty for questions that the ticket or context already settles.

| Constraint | Target |
|---|---|
| Valuable or covering questions on val | Better than the current prompt |
| Practice grading (`ADDENDUM` D.1) | No worse than today: 77% good, marked decision asked on 7/10, FS-12 gets 0 questions |
| Complete tickets get no questions | Required |

Deliver `training/out/gaps_prompt.candidate.txt` with the val metrics. The product owner decides whether to adopt it.

### 5.4 M2 and M3 fine-tuning

- **Base model.** Start from the Qwen3.5 model behind `qwen3.5:4b`. For M2, also try the smallest Qwen3.5 size that Ollama serves, and keep it if it meets the targets.
- **Method.** LoRA or QLoRA with Hugging Face TRL + PEFT, or Unsloth. Check the current documentation.
- **Format.** Use the model's chat template. The system prompt is exactly `checker/monitor_prompt.txt` (M2) or `checker/prompt.txt` (M3). The assistant turn is exactly the JSON output.
- **Validation.** Train on train, select on val, and report test once, at the end.
- **Export.** Merge the adapter, convert it to GGUF (Q4_K_M plus Q8_0), and write an Ollama `Modelfile` with no system prompt of its own. The product sends the prompt.
- **Tags.** `intent-monitor:v1` and `intent-checker:v1`.
- **Required check.** Run `eval/run_eval.py --split val --model intent-checker:v1` for M3, and the new `training/eval_monitor.py` for M2. Both must use the production code path through `checker/check.py` and `checker/monitor.py`.
- **Hardware.** A GPU with at least 16 GB of VRAM; QLoRA is fine at that size. CPU-only fine-tuning is not practical. Rented GPUs or paid teacher-model calls need the project owner's approval of the budget first.

## 6. Deliverables (`training` branch)

```
training/
  SOURCES.md          datasets used, licenses, counts, what was dropped and why
  REPORT.md           metrics on val and test per track, latency, spot-check agreement, known weaknesses
  pipelines/          one script per source → rows (reproducible, idempotent)
  data/m1|m2|m3/      derived rows where licenses allow; otherwise the scripts to regenerate them
  train_m2.py, train_m3.py, optimize_m1.py
  eval_monitor.py
  export/             Modelfiles and a script that builds the GGUF files
  out/                gaps_prompt.candidate.txt, model cards
```

Model weights are not committed. Publish them where the project owner chooses, with checksums in `REPORT.md`.
