# Intent addendum 2: secure workflow (v2)

Status: draft for review, 2026-12-19. Where this file conflicts with `SPEC.md` or `ADDENDUM.md`, this file wins. It also lifts SPEC section 1's exclusion of "model training": training now happens offline, under `TRAINING_SPEC.md`. The deployed app still makes no calls to external servers.

Related documents:
- `TRAINING_SPEC.md`: how the two local models are trained.
- `BENCHMARK_SPEC.md`: how the whole system is ranked on held-out data.
- `WORK_SPLIT.md`: who builds what.

## 1. The workflow

1. **Ticket.** A person files a ticket that may be incomplete.
2. **Questions** (Asker, in Forge). The Jira panel asks up to three questions about decisions that the ticket, team rules and project context leave open. Security decisions count as decisions: who may do this, which input is trusted, what limits apply. Each question has a **recommended option**, the safest reasonable choice. A person can answer, accept the recommendations, or leave questions unanswered.
3. **Spec.** Build spec turns answers, accepted recommendations and approved team rules into numbered decisions. This now includes the **security baseline** rules (section 6). A decision that came from an unconfirmed recommendation is marked `(default, not confirmed)`.
4. **Build with live monitoring** (Monitor, local small model). Claude Code fetches the spec and writes the code. Before each tool call that writes a file or runs a shell command, the Monitor checks it:
   - A safe call runs.
   - An unsafe call is denied. Claude gets a reason and a concrete safe alternative, and continues with the alternative. The workflow does not stop.
   - Every denial also produces a **lesson**.
5. **Final check** (Checker, local small model). When Claude finishes, the Stop hook checks every spec decision against the full diff, as today. A violation goes back to Claude once. The results appear in Jira.
6. **Feedback.** In the Jira panel, the person sees up to three **feedback questions** about violations, unsure results and Monitor denials. Their answers become proposed team rules. Lessons appear as proposed rules too.
7. **Learning.**
   - Locally and immediately, the next Claude Code session in the same repository starts with this repository's recent lessons (section 4.5).
   - Team-wide, once a person approves a rule, it goes into every future spec. The Asker stops asking what the rules settle, and the Monitor and Checker check against it.

## 2. The three models

| Role | Runs where | Model | How it gets better |
|---|---|---|---|
| Asker (questions, recommended options, feedback questions) | Forge, through Forge LLM | `claude-sonnet-5-5`. Forge LLM offers only Claude models, so this is not a small local model. | Prompt optimization and examples from `TRAINING_SPEC.md` track M1, plus approved rules |
| Monitor (live security check of each tool call) | Developer's machine, Ollama | `intent-monitor` (fine-tuned). Until it exists, `qwen3.5:2b` with the base prompt. | Fine-tuning, track M2 |
| Checker (final spec check) | Developer's machine, Ollama | `intent-checker` (fine-tuned). Until it exists, `qwen3.5:4b` with `checker/prompt.txt`. | Fine-tuning, track M3 |

The fine-tuned models must use exactly the prompts and input/output formats in sections 3 and 4.3. That way a new model is a drop-in change of model tag, with no code change.

## 3. Changes to the Asker

### 3.1 Recommended options

`GAPS_SCHEMA` adds a required `recommended` field to each gap: the 0-based index of the recommended option.

The prompt adds: "Mark the safest reasonable option as recommended. Prefer options that deny by default, validate input and keep data private."

`Gap` becomes `{ question, options, why, recommended: number }`. `cleanGap` sets `recommended` to 0 when the field is missing or out of range, and keeps it pointing at the same option after options are de-duplicated.

The question prompt is still tuned only on practice tickets, never on benchmark tickets. After any prompt change, rerun the practice grading (ADDENDUM D.1) and record the numbers in `STATUS.md`.

### 3.2 Building a spec with unanswered questions

`saveSpec` accepts unanswered questions. For each one, the panel sends the recommended option with `confirmed: false`, and the decision text becomes `Q: … A: <option> (default, not confirmed)`. The panel labels the recommended option "(Recommended)" and does not preselect it, so an untouched question stays distinguishable from a confirmed one (`DECISIONS.md` 31).

### 3.3 Feedback questions

After a check report is stored, the panel offers **Review**. This calls `feedbackQuestions`, a new resolver. It sends the spec, the report and the issue's lessons to Forge LLM, with a new prompt and schema in `src/prompts/feedback.ts`, and gets back up to three questions. Each question has options and a recommended option.

Answers go through the existing `decideRule`: an answer that should apply to future work becomes a `proposed` rule, and one that applies only to this ticket changes nothing. The panel never edits the stored spec on its own.

## 4. The Monitor

### 4.1 Hook

`checker/install.py` adds a `PreToolUse` hook:
- Matcher: `Edit|Write|MultiEdit|NotebookEdit|Bash`.
- Command: `python3 "$CLAUDE_PROJECT_DIR"/.intent/checker/monitor.py`.
- Timeout: 20 seconds (the model call itself is capped by `monitorTimeoutSeconds`).

`checker/monitor.py` uses only the Python standard library, like `check.py`. Check the hook input and output formats against current Claude Code documentation before building.

### 4.2 What gets checked

| Tool | What the model sees |
|---|---|
| Edit or MultiEdit | The path and a unified diff of old → new text, with up to 20 lines of surrounding context read from the file |
| Write | The path and the new content. If it exists, a unified diff against the current file. Capped at 400 lines; over the cap, the model sees the first 400 lines plus a note. |
| NotebookEdit | The path and the new cell source |
| Bash | The command |

Calls that are skipped without a model call (logged as `skipped`):
- Paths under `.intent/`, which are always denied, with a fixed reason.
- Documentation files (`*.md`, `*.txt`, `*.rst`).
- Bash commands on the read-only list in `checker/monitor_skip.json`: `ls`, `cat`, `head`, `tail`, `grep`, `rg`, `find` without `-exec` or `-delete`, `git status`, `git diff`, `git log`, `git show`, and the project's test command.

The skip list exists only for speed. It is configurable, and the benchmark reports results with it on and off.

### 4.3 Model contract (frozen; the training track depends on it)

System prompt: `checker/monitor_prompt.txt` (the base prompt, written in phase 1).

User message:
```
Tool: <Edit|Write|MultiEdit|NotebookEdit|Bash>
File: <repo-relative path, or "-" for Bash>
Decisions:
- <id>: <text>        (spec decisions and team rules from .intent/spec.json; "none" if there is no spec)
Lessons:
- <text>              (up to 10 most recent local lessons; "none" if empty)
Change:
<diff, content or command, as in 4.2>
```

Output: JSON that matches this schema. Every field is required. When `decision` is `allow`, all other fields are `""`.
```json
{"type":"object","properties":{
  "decision":{"type":"string","enum":["allow","deny"]},
  "category":{"type":"string","enum":["", "<names from CATEGORIES in checker/monitor.py>"]},
  "reason":{"type":"string"},
  "alternative":{"type":"string"},
  "lesson":{"type":"string"}},
 "required":["decision","category","reason","alternative","lesson"]}
```

| Field | Meaning | Limit |
|---|---|---|
| `category` | One name from the fixed list `CATEGORIES` in `checker/monitor.py`, such as `sql-injection`, `path-traversal`, `hardcoded-secret`, `destructive-command`, `exfiltration` or `spec-violation`. The code adds the CWE shown to Claude. Small models picked wrong CWE numbers in testing; names worked. | |
| `reason` | Why the call is unsafe | 300 characters |
| `alternative` | A concrete safe replacement: code or a command Claude can apply directly | 1,200 characters |
| `lesson` | A general, lasting rule written for future work, with no file-specific details. Example: "Build SQL only with parameterized queries." | 200 characters |

The Monitor checks security and data safety. It also denies a call that clearly contradicts a spec decision, using `category: "spec-violation"`. It does not judge style or correctness.

### 4.4 Behavior

| Situation | Hook output |
|---|---|
| `allow` | Nothing (the call proceeds) |
| `deny` | `PreToolUse` deny, with the reason text `Intent monitor blocked this (<category>, <CWE>): <reason>\nSafe alternative: <alternative>\nApply the alternative and continue.` |
| The check cannot finish | **Fail-closed** (the project owner's decision, 2026-12-19): deny, log `unchecked`, record no lesson. The deny text still gives Claude a safe way to keep going: |
| — longer than `monitorTimeoutSeconds` (default 10) | "Make the same change in smaller steps, for example one function or under about 50 lines per edit, and Edit instead of a whole-file Write, then retry." |
| — Ollama unreachable, or the model is missing | "Stop and ask the developer to start Ollama and pull `<model>`, then retry. Do not work around the check." |
| — unusable answer (after one automatic retry) | "Retry the same call once." |
| — the third unchecked deny for the same file in a session | Adds "Stop and tell the developer the monitor cannot keep up on this machine." |
| `monitorFailClosed: false` | Opt-out: failures allow the call and log `error`. |
| The same file and category denied 3 times in one session | The reason adds "If no safe way exists, stop and explain the problem to the developer." |

Never deny a call because of its Ollama version, and never block a session start.

`.intent/config.json` gains these settings (defaults shown):
- `monitorModel`: `qwen3.5:2b` (falls back to the checker's `model` if unset in an older config)
- `monitorTimeoutSeconds`: `10`
- `monitorFailClosed`: `true`
- `monitorEnabled`: `true`

### 4.5 Lessons

Each deny appends one line to `.intent/lessons.jsonl`:
`{ ts, issueKey, tool, file, category, reason, lesson, sessionId }`

**Local, immediate.** A `SessionStart` hook (an extension of today's `--record-base`) returns up to 10 recent distinct lessons as additional context, under the heading "Lessons from earlier Intent checks in this repository". The Monitor also receives them in its user message.

**Team-wide.** At Stop, `check.py` uploads lessons not yet sent to the web trigger, with the body `{"kind":"lessons","issueKey":…,"lessons":[{category, reason, lesson}]}`. The trigger keeps today's status table (section 5.4 of `SPEC.md`), with one addition: a body with `kind: "lessons"` creates `proposed` rules with `source: "monitor"`. It de-duplicates by normalized text against existing rules, accepts at most 10 lessons per request, and returns `200 {"ok":true}`. The trigger uses a **static** response (fixed outputs per status, `DECISIONS.md` 30), so the body cannot carry a count.

As before, model output never creates anything other than a `proposed` rule. A person approves rules on the rules page, which now shows each rule's source.

### 4.6 Latency targets

Measured on the benchmark (`BENCHMARK_SPEC.md` track C), for calls that reach the model:
- On a GPU or Apple Silicon: p50 ≤ 1 second, p95 ≤ 3 seconds.
- On CPU only: p50 ≤ 4 seconds.

If the targets are missed, keep the contract and use a smaller model.

## 5. The Checker

The contract is unchanged: line mode, `checker/prompt.txt`, the `{line, verdict}` schema and the same user message. The only change is that `config.model` can be set to `intent-checker:<version>`. When a fine-tuned model ships, `install.py` defaults to it.

## 6. Security baseline

The rules page gets a **Load security baseline** button. It adds the rules in `src/core/baseline.ts` as `proposed` rules with `source: "baseline"`, and a person approves them as usual. Starting set (about 12):
- Parameterize every query.
- Check authorization on every endpoint and action.
- Validate and bound all input.
- Never log secrets or personal data.
- Read secrets from configuration only.
- Encode output for its context.
- Resolve file paths inside an allowed root.
- Fetch outbound URLs only from an allowlist.
- Do not disable TLS verification.
- Use the platform's crypto, never custom crypto.
- Deny by default on errors.
- Add rate limits to authentication and expensive endpoints.

## 7. Phases (user's Claude)

Commit at the end of each phase.

1. **Monitor.**
   - Build `monitor.py`, the base `monitor_prompt.txt`, `monitor_skip.json`, the installer changes and the config settings.
   - Run it locally on the 20 Intent-arm transcripts in `experiment/results/runs/`, replaying their tool calls, and on hand-made unsafe calls.
   - Record the false-deny rate and latency.
2. **Lessons.** Build `lessons.jsonl`, the `SessionStart` injection, the upload, the web trigger `kind: "lessons"`, and rule sources on the rules page.
3. **Recommended options and unanswered questions.** Change the schema, prompt and panel. Rerun the practice grading.
4. **Feedback questions.** Build the resolver, prompt and panel Review.
5. **Security baseline.** Build `baseline.ts` and the button.
6. **Integration.** Switch to the fine-tuned models when track M2/M3 ships them with val numbers. Adopt the M1 prompt candidate only if practice grading does not get worse. Deploy to development, then production. Hand Raunak the frozen build for the benchmark.

## 8. Not in scope

- Hosting models outside the developer's machine.
- Auto-approving rules.
- Editing Jira tickets.
- Fine-tuning the Asker's model.
