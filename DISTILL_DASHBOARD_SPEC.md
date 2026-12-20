# Intent: distilled models and the build dashboard

Status: ready to implement, 2026-12-19. Owner: the **distillation and dashboard** workstream (`WORK_SPLIT.md`).

This spec covers two pieces of work for one collaborator:

- **Part A, the dashboard.** A local web page that shows the whole development cycle for one Jira ticket: the ticket, the context, the questions and answers, the spec, every tool call the Monitor allowed or stopped, the Checker's verdicts, and how much of the agreed intent ended up in the code. It is connected to the Checker model: it can re-run the check on the current code and shows results live while Claude Code works. **It is needed for the demo video, so it comes first.**
- **Part B, knowledge distillation.** Smaller versions of all three models (Asker, Monitor and Checker) that keep their accuracy at a fraction of the size and latency.

Read these first, in this order: `ADDENDUM-2.md` (the v2 product), sections 4 and 5 of it (the Monitor and Checker contracts), `TRAINING_SPEC.md` (data rules, which apply to you too), `training/README.md` and `training/REPORT.md` on the `training` branch (Aarush's data and code, which you reuse), and `WORK_SPLIT.md`.

---

## 0. Ground rules

1. **Your directories and branches.** `dashboard/` on branch `dashboard`, and `distill/` on branch `distill`. Change nothing else. If you need something from another workstream (a field in a log, a prompt change, a fix), write it in `distill/REQUESTS.md` or `dashboard/REQUESTS.md` and tell the project owner. Status goes in `dashboard/STATUS.md` and `distill/REPORT.md`; choices in `dashboard/DECISIONS.md` and `distill/DECISIONS.md`.
2. **Data you may read:** `eval/data/train.jsonl`, `eval/data/val.jsonl`, `practice/`, everything on the `training` branch, and `benchmarks/EXCLUDE.jsonl` on the `benchmarks` branch.
3. **Data you must never read:** `eval/data/test.jsonl`, the `experiment/` folder or branch (except `experiment/RESULTS.md`), `training/data/*/test.jsonl` (report test numbers once, at the very end, by running a script that prints only the aggregate), anything else on the `benchmarks` branch except `benchmarks/REPORT.md`, `TEST_SPEC.md`, and hidden tests.
4. **No secrets in commits.** Jira tokens come from environment variables at run time. `.intent/config.json` holds a token: the dashboard must never display, log or send it.
5. **Ask the project owner before spending money:** paid GPUs, Claude API calls, paid datasets. Free Kaggle GPUs and Claude Code on your own subscription are fine.
6. **No mock data in the dashboard.** It shows real files from a real repository. Test fixtures under `dashboard/tests/` are fine.
7. **Check library and platform details against current documentation** (Ollama, Hugging Face `transformers`, `trl`, `peft`, llama.cpp, Jira REST). If the documentation disagrees with this spec, follow the documentation and record the change in your decisions file.
8. **Commit identity.** Commit as yourself, with your own git identity.
9. Do not stop to ask questions this spec answers. For small gaps pick the simplest option, record it, and continue.

## 1. Schedule (Codegeist deadline Dec 22, 12:00 Pacific)

| When (Pacific) | Work | Cut line |
|---|---|---|
| Dec 19–20 | Dashboard D1–D5 (section A.9), on a real repository | D1–D5 must be done by **Dec 20, 22:00** |
| Dec 20 | Distillation data: teacher outputs for M2 and M3 (B.4) | |
| Dec 20–21 | Train and evaluate the M2 and M3 students (B.5, B.6) | Results by **Dec 21, 08:00**, so the project owner can decide at the 10:00 freeze |
| Dec 21, by 10:00 | Hand the dashboard over for merging to `main`, plus `distill/REPORT.md` | Anything not working by then is not shown |
| Dec 21 | Dashboard polish D6–D7 for the video | |
| After Codegeist | M1 (Asker) student (B.7); logit distillation if only sequence distillation was done | |

If something is late, it is dropped from the submission and described as future work. It is never shown half-working.

---

# Part A: the dashboard

## A.1 What it is

`dashboard/` is a small local web app. A developer runs it inside a repository where Intent is installed (`checker/install.py` has run, so there is a `.intent/` folder):

```bash
python3 path/to/dashboard/serve.py --repo .
```

It prints a URL such as `http://127.0.0.1:8765/?t=<random token>` and opens it in the browser. The page shows one Jira issue's whole cycle and updates while Claude Code is working.

**Technology:** Python 3.10+ standard library only for the server (the same rule as `checker/`), and one static page of plain HTML, CSS and JavaScript with no build step, no framework and no network requests other than to its own server. Do not load fonts, scripts or styles from a CDN. A small charting helper may be written by hand (inline SVG). This keeps it runnable on any developer machine with Python and nothing else.

## A.2 Data sources

The dashboard reads four sources. Everything except Jira is local, and nothing is sent anywhere except the optional Jira request and the optional local Ollama call.

### A.2.1 Local files in `<repo>/.intent/` (written by the product, contract frozen)

| File | Written by | Contents |
|---|---|---|
| `spec.json` | Claude Code, from `get-spec` | `{issueKey, createdAt, spec, decisions:[{id, text, source}]}`. `spec` is Markdown: `# <summary> (<key>)`, the description, `## Decisions` and `## Team rules`. Decision ids `a1, a2, …` come from answers; others are rule ids. An answer text looks like `Q: <question> A: <answer>`, with ` (default, not confirmed)` appended when nobody chose it. |
| `base` | SessionStart hook | The commit hash the session started from. The final diff is `git diff <base>` plus untracked files. |
| `sessions.jsonl` | SessionStart hook | One line per Claude Code session: `{v:1, ts, sessionId, base, lessonsInjected}`. |
| `monitor.log.jsonl` | Monitor (PreToolUse) | One line per tool call. See A.2.2. |
| `lessons.jsonl` | Monitor | One line per block that produced a lesson: `{ts, issueKey, tool, file, category, reason, lesson, sessionId}`. |
| `lessons.sent` | Checker (Stop) | A line count: lessons before it were uploaded to Jira. |
| `checks.jsonl` | Checker (Stop) | One line per Checker run. See A.2.3. |
| `result.json` | Checker (Stop) | The latest report: `{issueKey, specCreatedAt, model, checkedAt, results:[{id, verdict, evidence}]}`. |
| `config.json` | Installer | `{url, token, model, monitorModel, mode, ollama, …}`. **Read only `model`, `monitorModel`, `mode`, `ollama`, `monitorFailClosed` and `monitorTimeoutSeconds`. Never read, show, log or return `url` or `token`.** |
| `checker/` | Installer | The installed `check.py` and `monitor.py`. The dashboard imports functions from here (A.2.4). |

Treat every file as possibly missing, empty, half-written (the last line of a `.jsonl` may be cut off while a hook is writing it) or from an older version. Skip lines that do not parse. Never crash the page because of one bad line.

### A.2.2 `monitor.log.jsonl` rows

Fields (all optional except `ts`, `tool` and `outcome`):

| Field | Meaning |
|---|---|
| `v` | `2` for rows with the fields below; older rows have no `v` and only the first group |
| `ts` | ISO time, UTC |
| `tool` | `Edit`, `Write`, `MultiEdit`, `NotebookEdit` or `Bash` |
| `outcome` | `allow` (checked, safe), `skipped` (no model check needed, see `why`), `deny` (blocked), `unchecked` (could not be checked in time, so blocked: fail-closed), `error` (could not be checked, allowed because fail-closed is off), `disabled` |
| `file` | Path relative to the repository, or empty for Bash |
| `why` | For `skipped`: `read-only command`, `test command`, `documentation`, `cd` |
| `failure` | For `unchecked`/`error`: `timeout`, `unavailable` or `unusable` |
| `error` | Short error text for failures |
| `seconds` | Model time for this call |
| `sessionId` | Claude Code session id |
| `issueKey` | The spec's issue key at the time (v2) |
| `model` | Monitor model tag (v2) |
| `category`, `cwe` | For `deny`: category name (enum in `checker/monitor.py` `CATEGORIES`) and CWE id, or empty (v2) |
| `reason`, `alternative`, `lesson` | For `deny`: the model's reason, the safe alternative shown to Claude, and the general lesson (v2) |
| `change` | What the model saw, or would have seen: a unified diff for file tools, the command for Bash. At most 400 lines (v2) |

### A.2.3 `checks.jsonl` rows

`{v:1, ts, issueKey, specCreatedAt, model, mode, seconds, base, incomplete, diffFiles, diffAdded, diffRemoved, results:[{id, verdict, evidence}], blocked, uploaded}`

- `verdict` is `followed`, `violated` or `unsure`. `evidence` is the model's line, or starts with `ERROR:` when the model failed for that decision.
- `blocked` is true when this run sent Claude back to fix a violation. `uploaded` is true, false, or null when no web trigger is set.

### A.2.4 The Checker model (live connection)

The dashboard is connected to the Checker (M3) through the installed `check.py`. Import it from `<repo>/.intent/checker/check.py` with `importlib` (as `check.py` itself imports `monitor.py`), and use only these functions, whose signatures are frozen:

- `collect_diff(repo: Path, base: str | None) -> tuple[str, bool]`: the diff the checker sees, and whether it was cut short. Tracked files are git unified diffs (`diff --git`, `--- a/x`, `+++ b/x`, hunks). **Untracked (new, not yet added) files are `+++ <path>` followed by the whole file, with no `--- ` line before it and no `+` prefixes.** `check.py` `diff_stats(diff)` counts files and lines in this format; reuse its rule.
- `load_prompt(variant: str, folder: Path | None = None) -> str`, with variant `"line"`, `"line_reason"` or `"legacy"` from `config.mode` (`agree` uses `line` plus `line_reason`, as in `check.py` `_run`).
- `run_check(spec, diff, incomplete, prompt, model, url=<ollama>, mode=<mode>, reason_prompt=<...>) -> list[{id, verdict, evidence}]`.
- `_load_spec(path)` and `_load_config(root)` for reading files the same way the checker does. When you show the config, drop `url` and `token` first.

**Re-run check** (A.4.6) calls these with the current working tree. It runs in a background thread; the page polls for the result. It does **not** write `result.json`, `checks.jsonl` or `last`, and does not upload to Jira: it shows the answer and keeps it in memory, labeled "Dashboard re-check (not sent to Jira)".

### A.2.5 Jira (optional)

When `JIRA_SITE` (for example `https://one-atlas-ywfp.atlassian.net`), `JIRA_EMAIL` and `JIRA_API_TOKEN` are set in the environment, the server reads, with Basic authentication:

- `GET {site}/rest/api/3/issue/{key}?fields=summary,description,status,issuetype,project,reporter,created,updated` for the ticket. `description` is Atlassian Document Format (ADF): convert it to plain text and simple Markdown yourself (paragraphs, headings, lists, code blocks, links as text). Do not render HTML from it.
- `GET {site}/rest/api/3/issue/{key}/properties/intent-trace` for what happened in Jira (A.2.6). A 404 means the app has not written one yet; show "Not available" for those parts.

Without these variables, the dashboard still works from local files. The ticket's title and description come from `spec.json` (the `spec` Markdown starts with them) and the Jira-only parts say "Set JIRA_SITE, JIRA_EMAIL and JIRA_API_TOKEN to show this."

Cache Jira answers for 30 seconds. Time out after 10 seconds. Show Jira errors as a short note in the page; never show the token, and never put it in a URL.

### A.2.6 The `intent-trace` issue property (written by the product app)

The Forge app writes this property on the issue when someone clicks **Find gaps**, **Build spec** or **Review**. It is written as that person, so it is only written when they may edit the issue; otherwise the click still works and the property is not updated. Value (version 1; fields may be null):

```json
{
  "v": 1,
  "issueKey": "DEMO-1",
  "updatedAt": "2026-12-19T18:00:00Z",
  "context": { "updatedAt": "…", "source": "person|agent", "text": "first 2000 characters" },
  "gaps": {
    "at": "…", "model": "claude-sonnet-5-5",
    "questions": [ { "question": "…", "options": ["…", "…"], "why": "…", "recommended": 0 } ],
    "appliedRules": [ { "id": "…", "text": "…", "source": "person|agent|monitor|baseline" } ]
  },
  "spec": {
    "createdAt": "…",
    "answers": [ { "question": "…", "answer": "…", "confirmed": true } ],
    "ruleIds": ["…"],
    "decisions": [ { "id": "a1", "text": "Q: … A: …", "source": "DEMO-1" } ]
  },
  "feedback": { "at": "…", "questions": [ { "question": "…", "options": ["…"], "why": "…", "recommended": 0 } ] }
}
```

`spec.createdAt` matches `spec.json` `createdAt` when the local spec is the current one. If they differ, say "The spec in Jira is newer than the one in this repository" (or older) and show both times.

## A.3 Server

`dashboard/serve.py`:

- **Options:** `--repo <path>` (default `.`), `--port <n>` (default `8765`; if busy, try the next 10), `--no-open` (do not open a browser), `--issue <KEY>` (default: `spec.json` `issueKey`, else the most recent `issueKey` in the logs).
- **Bind to `127.0.0.1` only.** Never `0.0.0.0`.
- **Access token.** Generate a random token at start (`secrets.token_urlsafe(24)`). The page URL carries it once as `?t=`; the page keeps it in memory and sends it as the header `X-Dashboard-Token` on every API call. Reject API calls without it (403). Compare with `hmac.compare_digest`.
- **Host check.** Reject requests whose `Host` header is not `127.0.0.1:<port>` or `localhost:<port>` (403). This blocks DNS rebinding.
- **Headers on every response:** `Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`.
- **Static files** come only from `dashboard/static/`. Resolve paths and refuse anything outside it.
- **Read-only.** The only POST is `/api/recheck`. Nothing writes to the repository.
- **API (all JSON, all need the token):**

| Endpoint | Returns |
|---|---|
| `GET /api/overview?issue=KEY` | Everything for the page in one object (A.3.1). The page polls it every 2 seconds while the tab is visible. |
| `GET /api/diff?issue=KEY` | The final diff (from `collect_diff`), split per file, with per-file added and removed lines |
| `GET /api/call/<n>` | One monitor log row by its line number, with the full `change` |
| `POST /api/recheck` | Starts a re-check (A.2.4). 409 if one is running. Returns `{id}` |
| `GET /api/recheck/<id>` | `{state: running|done|failed, results, seconds, error}` |

Return `ETag` on `/api/overview` and honor `If-None-Match`, so polling is cheap.

### A.3.1 The overview object

Computed on the server, so the page only displays:

- `issue`: key, summary, status, type, project, reporter, created (from Jira, else from `spec.json`), and `source: "jira"|"local"`.
- `context`, `gaps`, `answers`, `feedback`: from `intent-trace`, else null.
- `spec`: `spec.json` (decisions parsed into `{id, kind: "answer"|"rule", question, answer, confirmed, text, source}`).
- `sessions`: from `sessions.jsonl` for this issue.
- `calls`: monitor rows for this issue (rows with `issueKey` equal to the issue, plus older rows without `issueKey` whose time is after `spec.createdAt`), without `change` (fetch it with `/api/call/<n>`).
- `monitorStats` (A.5.1), `checks` (from `checks.jsonl`), `latestCheck`, `coverage` and `retention` (A.5), `lessons` with `uploaded: true|false` from `lessons.sent`.
- `models`: Asker model from `intent-trace`, Monitor and Checker model tags from `config.json`, and whether Ollama answers (`GET {ollama}/api/tags`, 2 second timeout).
- `warnings`: a list of short texts, for example "Ollama is not running: every file change will be blocked (fail-closed)", "The Checker has not run since the last change", "3 calls were blocked because the monitor timed out".

## A.4 The page

One page, `dashboard/static/index.html`, with `app.js` and `app.css`. A left navigation lists the sections below, and the page scrolls. The top bar shows the issue key and summary, a status pill (`Building…` when a monitor row arrived in the last 60 seconds, otherwise `Idle`), and the time of the last update.

Use clear plain English. Every number has a label that says what it counts. Never show a status by color alone: pair every color with an icon or a word. It must work at 1280×720 (the video) and be readable at 125% browser zoom.

### A.4.1 Summary (top of the page)

Four large figures, each with a one-line explanation under it:

1. **Intent coverage:** decisions followed / decisions in the spec, from the latest check (A.5.2).
2. **Stopped:** number of blocked calls (`deny` + `unchecked`), with "N fixed by Claude" under it (A.5.3).
3. **Went through:** checked-and-allowed calls, with "and N quick-passed (read-only or tests)".
4. **Agent code kept:** the share of code Claude wrote in allowed changes that is still in the final diff (A.5.4).

Under them, the `warnings` list.

### A.4.2 Timeline: the whole cycle

A vertical timeline, oldest first, with one entry per event and the time of each:

1. Ticket created (Jira `created`).
2. Project context saved (`intent-trace.context.updatedAt`), with its first lines.
3. Find gaps: N questions, M team rules applied.
4. Spec built: N decisions, of which K are defaults nobody confirmed.
5. Each Claude Code session start, with "N lessons from earlier blocks given to Claude".
6. Tool calls, **grouped** so that runs of allowed or quick-passed calls collapse into one line ("14 calls went through") that expands. Each `deny` and `unchecked` is its own entry with its category.
7. Each Checker run: verdict counts, and "sent Claude back to fix a violation" when `blocked`.
8. Lessons uploaded to Jira as proposed rules.
9. Review questions asked (`intent-trace.feedback`).

Clicking an entry scrolls to its detail.

### A.4.3 Ticket and context

The ticket title, type, status and description (rendered as text). The project context the Asker saw, with its date and who saved it. Collapsed by default if longer than 15 lines.

### A.4.4 Questions and decisions

A table, one row per question from `intent-trace.gaps`:

| Question | Options (the recommended one marked "Recommended") | Answer | Confirmed? |

`Confirmed?` is "Yes" when a person chose the answer and "Default, not confirmed" otherwise. A question with no answer in the spec is shown as "Skipped". Under the table, the team rules applied to this ticket, each with its source as a label ("person", "agent", "monitor", "security baseline").

Then the spec's decision list exactly as Claude received it, each with its latest verdict (A.4.6) next to it.

### A.4.5 Monitor: what was stopped and what went through

- **Stopped** (each `deny` and `unchecked` as a card): time, tool, file or command, category and CWE (for example "tls-disabled · CWE-295"), the reason, the safe alternative, the lesson, the blocked change as a diff (collapsed, from `/api/call/<n>`), and the outcome:
  - **Fixed**: a later allowed call changed the same file (or, for Bash, a later allowed command) and the blocked lines are not in the final diff (A.5.3).
  - **Blocked code is in the final diff**: shown in red with a warning icon. This is what a reviewer must look at.
  - **Not retried**: nothing later touched that file.
  For `unchecked` rows, say why (`timeout`, `unavailable`, `unusable`) and that fail-closed blocked the change.
- **Went through**: a table of `allow` rows (time, tool, file or command, model seconds), and a collapsed table of `skipped` rows with their `why`. Each row expands to its change.
- **Monitor health**: calls per outcome as a horizontal stacked bar, p50 and p95 model seconds, the slowest 5 calls, the model tag, and whether fail-closed is on.

### A.4.6 Checker: was the spec met?

- The latest check: one row per decision with its verdict (Followed / Violated / Unsure, each with an icon), the evidence line, and whether the decision was a confirmed answer, a default or a team rule. Label the section "Advisory: a small local model checked this; a person should review the code."
- **Re-run check** button: runs the Checker on the current working tree (A.2.4), shows a progress state with elapsed seconds, then the new verdicts next to the stored ones, with changes highlighted. If Ollama is not running, say so and how to start it.
- History: one line per `checks.jsonl` row (time, counts, seconds, model, whether it blocked).
- If the newest monitor row is later than the newest check, show "Code changed since the last check."

### A.4.7 The code

The final diff from `/api/diff`, per file, collapsed by file, with added and removed line counts. Lines that came from a blocked change are marked (A.5.3). Lines added by allowed changes are not marked. Show at most 2000 lines per file, then "Show more".

### A.4.8 Lessons and rules

Each lesson with its category, the reason, whether it was uploaded to Jira, and "Given to Claude at the start of the next session" when a later session has `lessonsInjected > 0`. A link to the Intent rules page in Jira (`{site}/jira/software/projects/{project}/apps/…` is not stable: just link the issue, and say "Open the Intent rules page from the project sidebar").

### A.4.9 About this build

Models and versions (Asker, Monitor, Checker), Ollama status, checker mode, monitor timeout and fail-closed setting, `base` commit and current `HEAD`, the time span of the build and total model seconds, and a plain-English paragraph on what each part of Intent does (the four steps from `ADDENDUM-2.md` section 1). This is where a judge learns how to read the page.

## A.4.10 Project context tab (D8)

A tab where the developer reads and sets the project's context (the code summary Find gaps uses), without opening Jira.

- **Show:** the current context comes from `intent-trace.context` (A.2.6), with its date and who wrote it. If it is null, say "No project context saved for this project yet."
- **Draft:** a "Draft from this repository" button fills the text box with a starting summary built locally from the repository:
  - the README's first section and any "API", "Endpoints" or "Layout" sections;
  - the top-level folders;
  - the test command, if one is obvious.

  Keep the draft under 8000 characters. The developer edits it before saving. Never send anything without a click.
- **Save:** POST through the server to the Intent web trigger (A.10). The browser never sees the URL or the token. After saving, re-read `intent-trace` on the next poll and show "Saved. Find gaps uses it from the next run."
- **Remove:** saving empty text removes the context. Ask for confirmation first.

## A.5 Metrics (exact definitions)

Put these in `dashboard/metrics.py` as pure functions with unit tests.

### A.5.1 Monitor counts

For the issue's rows: counts per `outcome`; `checked = allow + deny`; `stopped = deny + unchecked`; `wentThrough = allow`; `quickPassed = skipped`; p50 and p95 of `seconds` over rows that have it.

### A.5.2 Intent coverage

From the latest check whose `specCreatedAt` equals `spec.json` `createdAt`:

- `coverage = followed / total`, where `total` = decisions in the spec.
- Also report `violated`, `unsure` and `notChecked` (decisions with no result, or with `ERROR:` evidence).
- Show it separately for **answers** (`a1, a2, …`) and **team rules**, and for **confirmed** vs **default** answers.
- If no matching check exists, coverage is "Not checked yet", not 0.

### A.5.3 Blocked changes: fixed or not

For each `deny`/`unchecked` row with a `change`:

1. Take the lines the blocked change would have added: lines starting with `+` (not `+++`) in the diff, or the whole command for Bash.
2. Normalize each line: trim, collapse whitespace. Ignore lines shorter than 8 characters after normalizing, and lines that are only punctuation or a closing bracket.
3. Look for each normalized line among the normalized added lines of the final diff (A.4.7).
4. `blockedLinesInFinal` = how many were found; `blockedLinesTotal` = how many were looked for.
5. **Fixed** when `blockedLinesInFinal == 0` and a later `allow` row touched the same file (for Bash: any later `allow` Bash row in the session); **Blocked code is in the final diff** when `blockedLinesInFinal > 0`; otherwise **Not retried**.

### A.5.4 Agent code kept

Over all `allow` rows for file tools in this issue: collect the normalized added lines (same normalizing). `agentCodeKept = (added lines found in the final diff) / (all added lines)`, counting each distinct line once. This shows how much of what Claude wrote survived to the end, after its own rewrites and after Monitor-driven fixes. Show it with the counts ("812 of 940 lines").

### A.5.5 Edge cases

No spec: show only the Monitor and the code, with "No Intent spec in this repository: build one in the Intent panel in Jira." No monitor rows: "The Monitor has not seen any tool calls yet." No `base`: use the diff against `HEAD`, and say so. Not a git repository: show the files' data and "Not a git repository: the code view is off."

## A.10 Writing project context (product contract, live on development since 3.2.0)

The dashboard server may send one kind of write to Jira: project context, through the same web trigger and token that `check.py` uses. Read `url` and `token` from `.intent/config.json` **only inside the server**, and never return them to the page.

```
POST <config.url>
x-intent-token: <config.token>
Content-Type: application/json

{"kind": "context", "issueKey": "DEMO-1", "text": "<at most 8000 characters; empty removes the context>"}
```

| Status | Meaning |
|---|---|
| 200 `{"ok":true}` | Saved (or removed). It applies to the issue's project. The rules page shows it as written by "Intent dashboard". |
| 400 | Bad body, or text over 8000 characters |
| 401 | Wrong or missing token |
| 404 | The issue has no Intent spec. Only an issue with a spec can set its project's context, so a token cannot write to unrelated projects. |

Add `POST /api/context` to the server API (A.3), with `{text}` in the body and the token header check, plus a test that the response never contains the web trigger URL or token.

## A.11 In-Jira Build report (product side, live on development since 3.3.0): do not rebuild it

Jira now has a short, read-only view of each build, so judges see results without the local dashboard:
- the issue panel has two tabs, **Spec** and **Build report** (decisions followed, stopped, went through, rules learned, a table of what the Monitor stopped, and verdicts per decision);
- the project page, now titled **Intent**, opens on a **Dashboard** tab with one row per issue with a spec.

Your local dashboard stays the full view: timeline, code and diff, the "agent code kept" metric, per-call detail, and distillation results. Do not copy the Jira views; link to the issue instead.

At Stop, `check.py` now also uploads a **Monitor summary**, with no code and reasons redacted, through the same web trigger:

```
{"kind": "monitor", "issueKey": "DEMO-1",
 "summary": {"model", "counts": {"allow","deny","unchecked","skipped","error","disabled"},
             "p50Seconds", "p95Seconds", "firstAt", "lastAt", "sessions"},
 "blocked": [{"ts","tool","file" ("" for Bash),"outcome" (deny|unchecked),"category","cwe","reason","alternative","failure"}]}
```

`blocked` holds the newest 50. The responses are 200, 400 (bad body), 401 (bad token) and 404 (no spec). Use `check.monitor_summary(root, issue)` if you want the same numbers; do not change its output.

## A.6 Files

```
dashboard/
  README.md            how to run, with screenshots
  STATUS.md            what works, what is untested, what is blocked
  DECISIONS.md
  REQUESTS.md          what you need from the product workstream
  serve.py             server (stdlib)
  sources.py           reading .intent files, git and Jira (stdlib)
  metrics.py           A.5 (stdlib, pure)
  adf.py               Jira ADF to text
  static/index.html, app.js, app.css
  tests/               pytest for sources, metrics, adf and server security; fixtures here
  tests/test_ui.py     Playwright: loads the page on a fixture repository and screenshots each section
```

## A.7 Security checklist (each one is a test)

- Server binds to 127.0.0.1 only.
- API without the token: 403. Wrong token: 403. Bad `Host`: 403.
- Static path traversal (`/static/../serve.py`, encoded variants): 404.
- `url` and `token` from `config.json` never appear in any response, log line or page (test: put a unique token in a fixture config and grep every API response for it).
- All text from files, Jira and the models is inserted with `textContent` or escaped, never `innerHTML`. A fixture with `<script>` in a reason, a file name, a decision and a Jira description must show it as text.
- CSP and other headers are present on every response.
- No outbound request except to `JIRA_SITE` and to the configured Ollama URL.

## A.8 Testing

- `python3 -m pytest dashboard/tests -q` passes.
- Fixtures: build a small git repository in a temp folder in the test, with `.intent/` files that cover every outcome, an `unchecked` row, an old-format row without `v`, a cut-off last line, a blocked change that was fixed, one whose code is still in the final diff, and one not retried.
- A UI test with Playwright (installed in the project owner's cloud sessions; locally `pip install playwright`) opens the page and checks every section renders with no console errors, then saves screenshots to `dashboard/screenshots/`.
- **Real-run check (required).** Run the dashboard against a real Intent build: install Intent into a scratch repository (`python3 checker/install.py <repo> …`), build a spec in Jira, run Claude Code on the ticket with Ollama running, and watch the dashboard update live. The demo ticket is `DEMO-1` ("Send task updates to a webhook") on `https://one-atlas-ywfp.atlassian.net`; ask the project owner for access and a token. Record what you saw in `dashboard/STATUS.md`.

## A.9 Milestones

| | Done when |
|---|---|
| D1 | Server with token, host check, headers; overview from local files only; Summary and Monitor sections render on a real `.intent/` folder |
| D2 | Timeline, Questions and decisions (from `spec.json`), Checker section with history, Code view |
| D3 | A.5 metrics with tests; Stopped cards show Fixed / In final diff / Not retried |
| D4 | Re-run check through the installed `check.py` and Ollama |
| D5 | Jira source: ticket, `intent-trace` (context, questions with Recommended, answers, feedback) |
| D6 | Live updates while Claude Code works (polling with ETag), "Building…" status, warnings |
| D7 | Visual polish for the video at 1280×720; README with screenshots |
| D8 | Project context tab (A.4.10) using the A.10 write. Stretch: only after D1–D7 |

---

# Part B: knowledge distillation for size

## B.1 Goal

Make each of Intent's three models as small and fast as possible without losing the accuracy that matters, by training a small **student** model to copy a larger, better **teacher**.

| Track | Model now | What it does | Runs on | Student targets |
|---|---|---|---|---|
| **M1 Asker** | Claude Sonnet 5.5 through Forge LLM | Reads a ticket, rules and project context; returns up to 3 questions with options and a recommended option (`src/prompts/gaps.ts`) | Atlassian (Forge) | `qwen3.5:2b`, then `qwen3.5:0.8b` |
| **M2 Monitor** | `qwen3.5:2b` (or Aarush's `intent-monitor:v1`) | Checks each tool call; allow or deny with category, reason, alternative, lesson (`ADDENDUM-2` 4.3) | Developer machine (Ollama) | `qwen3.5:0.8b` |
| **M3 Checker** | `qwen3.5:4b` (or Aarush's `intent-checker:v1`) | Checks each spec decision against the diff; one line per decision (`ADDENDUM-2` 5) | Developer machine (Ollama) | `qwen3.5:2b`, then `qwen3.5:0.8b` |

All three base sizes exist in the Ollama library (`qwen3.5:0.8b`, `qwen3.5:2b`, `qwen3.5:4b`). Check the Hugging Face model ids that match them before training.

**Why size matters:** the Monitor runs before every file change and every shell command, so its latency is felt on every step. On a CPU-only laptop the 2B model takes 3.6–5.5 s per check; the demo needs a GPU for it to feel instant. A 0.8B student that keeps its recall makes the Monitor usable on ordinary laptops. The Checker runs once per stop and takes 13 s on CPU at 4B.

### B.1.1 Platform limit for M1

Forge LLM offers only Atlassian-hosted Claude models. **A distilled M1 cannot run inside the Forge app**: a Forge function cannot reach a model on the developer's machine, and calling an outside model server would send ticket text off Atlassian's platform and lose the "Runs on Atlassian" eligibility. So the M1 student is for:

1. A local **offline Asker** (`distill/m1/ask_local.py`) that produces the same JSON as the panel's Find gaps, for teams that cannot send tickets to any hosted model, and for the dashboard and benchmark harness.
2. Evidence of how small the Asker can be, for the write-up.

The Forge app keeps Forge LLM. Record this in `distill/DECISIONS.md` as decision 1. M1 is last in priority (B.7) and is cut from the Codegeist submission if M2 and M3 are not done.

## B.2 Contracts you must not break

A student must be a drop-in replacement through Ollama:

- **M2:** the system prompt is `checker/monitor_prompt.txt`, the user message is built by `checker/monitor.py` `build_message`, and the output must parse with `monitor.py` `parse_result` (JSON with `decision`, `category` from the `CATEGORIES` enum, `reason`, `alternative`, `lesson`). The Ollama request uses `format` with `MONITOR_SCHEMA`.
- **M3:** prompts are `checker/prompt.txt` (line mode) and `checker/prompt.line_reason.txt`; output is parsed by `check.py`. Use the same message builders.
- **M1:** system prompt `GAPS_PROMPT`, output schema `GAPS_SCHEMA` (`src/prompts/gaps.ts`), cleaned by the same rules as `src/core/gaps.ts` `cleanGap` (at most 3 questions, 2–3 options each, `recommended` a valid index or 0).
- **Training prompts must match production byte for byte.** Aarush's `training/tests/test_messages.py` already checks this for M2 and M3; copy its approach for every track.
- **Model tags:** `intent-monitor:v1-0.8b`, `intent-checker:v1-2b`, `intent-checker:v1-0.8b`, `intent-asker:v1-2b`, `intent-asker:v1-0.8b`. Each comes with a `Modelfile` in `distill/export/` (same template and parameters as Aarush's in `training/export/`), so `ollama create` reproduces it. The project owner switches `monitorModel` or `model` in `.intent/config.json` to adopt one.

## B.3 Method

Use two kinds of distillation, in this order:

1. **Sequence-level distillation (required).** The teacher writes outputs for many inputs; the student is fine-tuned (LoRA, like `training/train.py`) on those outputs, mixed with the gold labels. Where a row has a gold label and the teacher disagrees with it, **the gold label wins** (drop the teacher's output for that row, keep the gold one). This works with any teacher, including Claude.
2. **Logit distillation (stretch, M2 and M3 only).** When the teacher is an open-weights Qwen3.5 model (Aarush's fine-tuned 4B or 2B), also match the teacher's token probabilities on the output tokens:
   - Loss = `α · CE(gold) + (1 − α) · T² · KL(softmax(teacher/T) ‖ softmax(student/T))`, with `T = 2`, `α = 0.5`, on assistant output tokens only (mask the prompt).
   - Precompute the teacher's top-20 log-probabilities per output token once and store them (`distill/data/<track>/teacher_topk.*`, not committed if large), so the T4 holds only the student while training. Renormalize over the top-20 for the KL.
   - **Check first** that teacher and student tokenizers are identical (same vocabulary size, same ids for the same strings, same special tokens). If they are not, skip logit distillation and record it.

**Teachers per track:**

| Track | Teacher, in order of preference | Notes |
|---|---|---|
| M2 | Aarush's `intent-monitor:v1` if it beats base on val; else Claude (via `claude -p` with the production prompt) | Claude labels: ask the owner before using the API; Claude Code on your own subscription is fine |
| M3 | Aarush's `intent-checker:v1` if it beats base on val; else Claude | Same |
| M1 | Claude Sonnet 5.5 with the production prompt (this is the production model) | Through the app's own `findGaps` code with a CLI adapter, as `experiment/RESULTS.md` describes |

If Aarush's models are not ready by Dec 20 18:00, use Claude as the teacher for M2 and M3 and do sequence-level distillation only.

**Quantization:** export each student to GGUF at `Q4_K_M` and `Q8_0` (Aarush's `export/build_gguf.sh`), evaluate both, and recommend one.

## B.4 Data

Start from Aarush's final splits on the `training` branch: `training/data/m2/{train,val}.jsonl` (826 / 123 rows) and `training/data/m3/{train,val}.jsonl` (930 / 108 rows). They already respect `EXCLUDE.jsonl`. Do not use their `test.jsonl` until the final report (rule 0.3).

**Augmentation (more teacher outputs = better students).** For train only, generate extra unlabeled inputs and label them with the teacher:

- **M2:** variations of train rows: rename variables and files, move the unsafe line within the change, switch between `Write` and `Edit` diffs, and Bash commands rebuilt from `training/pipelines/bash_templates.py` with new hosts, paths and flags. Include safe look-alikes (TLS turned on, parameterized SQL, `secrets` instead of `random`), so the student does not learn "any mention of TLS means deny". Target 3,000 rows, about 35% deny (the train mix).
- **M3:** for each train row, new diffs that follow, violate or leave unclear the same decision. Target 3,000 rows with the train label mix.
- **M1:** tickets from public Jira datasets (for example the Public Jira Dataset by Montgomery et al., or the Kaggle `cesaranasco/jira-dataset`), filtered to stories, tasks and bugs with a description of 30–400 words. **Drop every ticket whose project or repository appears in `benchmarks/EXCLUDE.jsonl`, and every Apache Commons ticket** (the benchmark's track A may use them). Add `practice/` tickets to val only. Target 2,000 train and 200 val tickets. Project context: none for most rows; for 20% of rows, a short made-up context in the style of `practice/context.md`, generated by the teacher, labeled as generated in the row.

Every generated row records `source`, `generator`, `teacher` and the seed. Dedupe against val (exact, and by normalized code hash for M2/M3) and against `EXCLUDE.jsonl`. Write `distill/data/<track>/stats.json` with counts and label mixes. Spot-check 5% by hand (a person, not only an AI) before training; record the agreement rate.

## B.5 Training

- Reuse `training/train.py` and `training/kaggle_train.ipynb` as the base (copy into `distill/`, do not edit Aarush's files). Add the distillation loss (B.3) behind a flag.
- LoRA on all attention and MLP projections, rank 16, alpha 32, dropout 0.05; 3 epochs; learning rate 2e-4 with cosine decay; max sequence length set from the 99th percentile of train lengths; fp16 on a T4.
- Seed everything. Save `distill/out/<track>-<student>-<method>_report.json` with the config, data hashes, train loss curve and val metrics.
- Free Kaggle T4: about 1–2 hours per 0.8B run, 2–3 hours per 2B run. Plan the runs: M2 0.8B (sequence), M3 2B (sequence), M3 0.8B (sequence), then logit-distillation variants if time allows.

## B.6 Evaluation and adoption gates

Evaluate every student **through the production path** (Ollama, `checker/monitor.py` and `checker/check.py`, using `training/eval_monitor.py` and `eval/run_eval.py --split val`), on the same machine as its teacher and base model, with the same settings.

Report for each: val metrics, model file size on disk, peak RAM, and p50/p95 latency on CPU and on a GPU or Apple Silicon machine if available, plus the unusable-output rate.

**A student is recommended for adoption only if all of these hold on val:**

| Track | Gate |
|---|---|
| M2 Monitor | recall ≥ teacher recall − 0.03; false denies ≤ 0.05; category accuracy ≥ teacher − 0.05; unusable ≤ 1%; p50 CPU latency ≤ 60% of the 2B model's |
| M3 Checker | accuracy ≥ teacher − 0.03; violations caught ≥ teacher − 0.05; false flags ≤ teacher + 0.03; unusable ≤ 1% |
| M1 Asker | schema-valid ≥ 99%; judged as good as or better than the teacher on ≥ 80% of val tickets (B.7); practice grading (`practice/answer_key.md`) at least 70% good questions |

For the Monitor, recall matters more than anything: a smaller Monitor that misses attacks is worse than a slow one. Never trade recall for speed beyond the gate.

Put the results in `distill/REPORT.md` as a table per track: base model, teacher, each student (size, latency, metrics, gate pass/fail), and a one-line recommendation. Test-split numbers are reported once, at the end, after the project owner has chosen.

## B.7 M1 (Asker) details

- **Data:** B.4. Teacher outputs come from the production `findGaps` (same prompt, schema, model and cleaning) with a CLI adapter, as the experiment harness did (`experiment/RESULTS.md`, "How it was run").
- **Student input/output:** system prompt `GAPS_PROMPT`; user message the same JSON the app sends (ticket key, summary, description, rules, projectContext); output JSON matching `GAPS_SCHEMA`, run through `cleanGap`'s rules.
- **Judge:** for each val ticket, a Claude judge sees the ticket, the teacher's questions and the student's questions in random order (not told which is which), and says which set better covers decisions a developer would otherwise guess, with a tie allowed. Report win/tie/loss.
- **Practice grading:** run the student on `practice/tickets/` and grade with the same method as `practice/README.md`. Practice tickets are allowed for tuning, so also report on the val tickets, which are not.
- **Local runner:** `distill/m1/ask_local.py --ticket <file.json> [--rules <file>] [--context <file>]` prints the cleaned questions JSON. Stdlib only, Ollama at `http://localhost:11434`.

## B.8 Files

```
distill/
  README.md  REPORT.md  DECISIONS.md  REQUESTS.md
  pipelines/   augmentation and teacher labeling per track
  data/<track>/train.jsonl, val.jsonl, stats.json  (generated; commit if under 20 MB)
  train_distill.py      (copied from training/train.py, plus the KD loss)
  kaggle_distill.ipynb
  export/Modelfile.*, build_gguf.sh, install_models.sh
  m1/ask_local.py
  tests/   prompts match production byte for byte; data contracts; no test-split leakage
  out/     reports per run
```

## B.9 Hand-over

By Dec 21, 08:00 Pacific, `distill/REPORT.md` has the M2 and M3 results and a recommendation per track, and the GGUF files are where the project owner can pull them (a Hugging Face repository or a release asset; never commit weights).

**When you are finished, add this block to `distill/REPORT.md` and push.** The benchmark run waits for it: the check in `handoff/BENCHMARK_RUN_PROMPT.md` looks for it every 20 minutes. It is an HTML comment, so it doesn't show when the report is rendered:

```
<!-- benchmark-handoff
status: ready
monitor: <tag of the recommended Monitor student, e.g. intent-monitor:v1-0.8b, or none if no student passed its gate>
checker: <tag of the recommended Checker student, or none>
download: <exact command or URL to get the student GGUF files and their Modelfiles>
sha256-monitor: <sha256 of the Monitor student GGUF>
sha256-checker: <sha256 of the Checker student GGUF>
-->
```

Use `status: in progress` until everything is pushed, then change it to `ready`. Put the Modelfiles for the student tags under `distill/export/` on the `distill` branch. The project owner decides at the 10:00 freeze. After Codegeist, M1 and any logit-distillation variants follow the same report format.

---

# Product-side commitments (the project owner's Claude delivers these)

So that you are not blocked:

1. **Done 2026-12-19:** `monitor.log.jsonl` v2 fields, `checks.jsonl`, `sessions.jsonl` (A.2.1–A.2.3), checked with the real models on a scratch repository.
2. **Done 2026-12-19 on development:** the `intent-trace` issue property (A.2.6). It needs a new Jira permission (`write:jira-work`), so the app was upgraded on the site; production gets it at the Dec 21 freeze.
3. The functions listed in A.2.4 keep their signatures.
4. On Dec 21 the project owner merges `dashboard/` into `main` if D1–D5 pass the real-run check.
5. **Done 2026-12-19 on development (3.2.0):** setting project context through the web trigger (A.10). Checked live: 200 on DEMO-1, 404 for an issue without a spec, 401 with a wrong token, 400 without text.

6. **Done 2026-12-19 on development (3.3.0):** the in-Jira Build report and the Monitor summary upload (A.11). Checked live on DEMO-1: 200, then 400, 401 and 404 for a bad body, a bad token and an issue with no spec.

Questions or changes to these contracts go in your `REQUESTS.md` and to the project owner.
