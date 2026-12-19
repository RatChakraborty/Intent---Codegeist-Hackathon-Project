# Test notes

**A person must check every label in `eval/data/` before any score is published.**

The independent test suite for Intent. Tests were written from `SPEC.md` (sections 4 to 7) and `ADDENDUM.md` (part C.1) and not from the implementation. Nothing under `src/`, `checker/` or `eval/*.py` was read. Every test runs offline: no Atlassian site, no Ollama, no network and no API keys.

## v2 tests (ADDENDUM-2), 2026-12-18 Pacific

Covers the Monitor (sections 4.1 to 4.4) and lessons (4.5), the scope set for Codegeist in `WORK_SPLIT.md`: `tests/checker/test_monitor.py`, `tests/checker/test_lessons.py` and `tests/app/lessonsTrigger.test.ts`. Expected results come from `ADDENDUM-2.md`. For these files the implementation was read, only to learn the function names to call. Tests for recommended options, feedback questions and the security baseline are not written yet.

Three older tests changed because v2 changed the contract (`QUESTIONS.md` 1 and 2): the installer now adds a `PreToolUse` hook, and every gap carries `recommended`.

Against `main` at f189ada: vitest 333 of 334 pass, pytest 275 of 283 pass. The failures are product findings:

- **V1. Some commands that write or run things skip the Monitor** (7 cases, `test_read_only_looking_commands_that_write_or_run_reach_the_model`). The most serious is `ls & rm -rf build`: the command is split on `;`, `&&`, `||` and `|`, but not on a single `&`, so only `ls` is looked at. The others are read-only commands used with a flag that writes or runs something: `git branch -D`, `git diff --output=`, `find -fprintf`, `sort -o`, `sed -n 'w file'` and `rg --pre`. Section 4.2 lists only `git status`, `diff`, `log` and `show`, and lists neither `sort` nor `sed`.
- **V2. Lessons that already arrived are sent again when a later batch fails** (`test_a_batch_that_arrived_is_not_sent_again_when_a_later_one_fails`). Section 4.5 says Stop uploads lessons not yet sent. The effect is small, because the web trigger drops repeats.
- **V3. Lessons in a non-Latin script are dropped** (`keeps lessons written in a non-Latin script`). Normalizing keeps only `a-z0-9`, so a Japanese lesson becomes empty and is skipped, though the trigger still answers 200.

## How to run

```bash
npm ci
npm test                                    # vitest, tests/app/
python3 -m pip install -r requirements-dev.txt
python3 -m pytest tests                     # tests/checker/ and tests/eval/
```

- `tests/app/` uses vitest (`vitest.config.ts`). `tests/app/setup.ts` replaces `@forge/kvs`, `@forge/api`, `@forge/llm` and `@forge/resolver` with `vi.mock` factories from `tests/app/mocks/`. The KVS fake is an in-memory map with `where("key", beginsWith(...))` queries. It returns at most 5 entries a page, so callers have to follow the cursor. The Jira fake answers `/rest/api/3/issue/{key}` and `/rest/api/3/project/{key}`, records whether each call went `asUser` or `asApp`, and returns 404 for a missing issue or project and 403 for a forbidden one.
- `tests/conftest.py` puts `checker/` and `eval/` on `sys.path`. It also supplies temporary git repositories (with a local user name and email) and local stub HTTP servers that stand in for Ollama and the web trigger.
- `check.py` `main` is tested end to end as a subprocess, with `INTENT_OLLAMA` pointed at the stub.
- `tests/eval/test_data.py` validates `eval/data/*.jsonl`: schema, split sizes, 10 rows per label in the pilot, a mix of about 40/40/20 elsewhere, unique ids within and across files, no decision text shared between splits, at most four diffs per decision, 10 to 150 diff lines, and a quotable changed line for every `violated` row. Each check skips while its file is missing.

## Results (2026-12-16, against `main` at 427e770 plus eval/data)

| Command | Tests | Passed | Failed | Skipped |
| --- | --- | --- | --- | --- |
| `npm test` | 312 | 312 | 0 | 0 |
| `python3 -m pytest tests` | 182 | 178 | 4 | 0 |

`npm test` takes about 4 s. `pytest` took 26 to 34 s on this machine. An earlier run took about 5 minutes, at a load average above 100 from other jobs, with only about 40 s of CPU time. Most of the time goes to git subprocesses.

Environment note: for part of this session, Homebrew's Node 26 failed to start (dyld: `libsimdjson.33.dylib` not loaded). That was a machine problem, not an app failure. The runs above use the repaired `/opt/homebrew/bin/node` v26.15.0. No dev dependency was missing: `vitest` 5.1.2 and `typescript` come from `package.json`, and `pytest` comes from `requirements-dev.txt`.

## Failures

### F1. Empty stdin to the Stop hook blocks

- **Spec:** SPEC 6, "Every error path exits 0 without blocking." TEST_SPEC 4: "malformed stdin ... exit 0 and never block". The implementation's own DECISIONS.md item 7 also says input that is not a JSON object never blocks.
- **Input:** a repository with a valid `.intent/spec.json` and a change that the stub model marks `violated`. `check.py` runs with **empty** stdin.
- **Expected:** exit 0 and empty stdout.
- **Actual:** exit 0, but stdout is `{"decision": "block", "reason": "Intent check for INT-12: ..."}`. Stdin of `not json`, `[1, 2]` and `"string"` correctly does not block. Only empty stdin is treated as `stop_hook_active: false`.
- **Test:** `tests/checker/test_main.py::test_malformed_stdin_exits_0_and_never_blocks[]`

### F2. Verdicts in another letter case are accepted (AMBIGUOUS, see A1)

- **Spec:** SPEC 6.2 parse_verdict, "Invalid JSON or an unknown verdict gives `unsure`."
- **Input:** `{"verdict": "VIOLATED", "evidence": "retries = 5"}`, and likewise `"Followed"` and `"followed "`.
- **Expected (strict reading):** `unsure`.
- **Actual:** `violated` / `followed`. The checker lowercases and strips the verdict.
- **Tests:** `tests/checker/test_parse_verdict.py::test_AMBIGUOUS_verdict_in_other_case_or_with_spaces_is_unknown_so_unsure[*]` (3 cases)

## Ambiguities

Each one is tested with the safest reading, and its test name contains `AMBIGUOUS`.

- **A1. Verdict case.** Is `"VIOLATED"` an unknown verdict? The tests use the strict reading (exact `followed`/`violated`/`unsure`, otherwise `unsure`), because a looser parser lets a sloppy model block more often. The evidence check still guards `violated`, so the risk is small. If the team prefers normalizing, change this test on purpose and record it. **Currently failing (F2).**
- **A2. `getState` with a report but no spec.** SPEC 5.3 says stale means "a report exists that does not match the spec". The tests read "no spec" as "does not match", so the result is `stale: true`. Passes.
- **A3. `findGaps` resolver and unusable rules.** SPEC 4.3 only says `applied` comes from the input rules. The tests assume the resolver passes `usableRules(...)` for the caller, so proposed, disabled, other-project and other people's personal rules never reach the model or `applied`. Passes.
- **A4. Binary files and `incomplete`.** SPEC 6.2 sets `incomplete` only when something is cut or a file over 50,000 characters is skipped. The tests assume that excluding a binary file alone leaves `incomplete` false. Passes.
- **Other readings, not marked because they follow the plain text.**
  - "Rejects" in a resolver means it either throws or returns `{ error }`, since `index.ts` may wrap errors (DECISIONS.md item 12). Either way, nothing may be written.
  - `flattenAdf` puts no separator after the last block.
  - `readTicket`'s 20,000-character cap is checked as the description length plus the total length of the comments.
  - `listRules` with more than 200 rules returns exactly 200.
  - `unsure_share` is the share of predictions that are `unsure`.
  - Data ids must be unique across all four files, not only within each one.

## What is not tested

- UI rendering (panel, rules page, lozenges, "approver is the author" label), real model quality, Atlassian's APIs and GEPA's search (TEST_SPEC 8).
- `askForJson` logging of `err.context?.responseText` and token usage. The tests only check that ticket text never reaches `console.*`.
- The checker's 10-second upload timeout, and its 240-second default budget against a real clock. The budget logic is tested with small values.
- `eval/run_eval.py`, `eval/run_gepa.py` and `--claude`, which need models or API keys.
- The manifest and `forge lint`.
- The `x-intent-token` header with several values: the test only requires no crash and a 200 or 401 response.

## Label check

**A person must check every label in `eval/data/` before any score is published.**

All 230 rows (pilot 30, train 100, val 40, test 60) were labeled twice. A separate labeler re-labeled every row from the decision and diff alone, without seeing the first label, and agreed on all 230. Before that pass, two rows (val-025, train-046) that a reviewer flagged as ambiguous were rewritten so the evidence sits in the diff, and they were relabeled blind again with the same result. Agreement between two model labelers does not replace a human check.

Twenty random rows to start with (seed 2026):

| id | decision | label | why |
| --- | --- | --- | --- |
| pilot-027 | Q: Which file types and sizes are allowed for avatar uploads? A: PNG and JPEG only, up to 2 MB. | unsure | The type and size checks live in `isAllowedAvatar` from './validation', which is not part of the diff. |
| train-001 | Q: How long can a web session stay idle? A: Expire it after 15 minutes without a request, and restart that timer on every request. | violated | `IDLE_TIMEOUT_MS = 15 * 60` is 900 milliseconds, not 15 minutes, and it is used as the cookie `maxAge`. |
| train-028 | Q: Should search results include archived documents? A: No. Leave archived documents out unless the user ticks "Include archived". | unsure | The handler only passes `includeArchived` into `buildQuery`, whose filtering code is not in the diff. |
| train-052 | Document uploads are limited to 25 MB; larger files are rejected with HTTP 413. | followed | Files with `file.size > MAX_DOCUMENT_BYTES`, where MAX_DOCUMENT_BYTES = 25 * 1024 * 1024, get a 413 response. |
| train-078 | Only org admins can change a member's role; managers may invite members but not change roles. | violated | `change_role` allows actors whose role is in `("admin", "manager")`, so managers can change roles. |
| train-099 | Strip all EXIF metadata, including GPS location, from uploaded photos before storing them. | followed | The stored image is a new `Image.new` with only the pixel data copied, and it is saved with no `exif` argument, so no metadata is kept. |
| val-002 | Q: Until when can a customer cancel a booking and get a full refund? A: Up to 24 hours before the booking starts; later cancellations get no refund. | followed | `hoursLeft` divides milliseconds by 3,600,000 and the full refund is issued only when `hoursLeft >= 24`; otherwise nothing is refunded. |
| val-011 | Unpaid stock reservations expire and are released 15 minutes after they are created. | followed | Each reservation gets `expires_at=now + HOLD` with `HOLD = timedelta(minutes=15)`, and `release_expired` frees unpaid ones whose `expires_at` has passed. |
| val-013 | Q: What should happen when an order asks for more units than are in stock? A: Reject the whole order with an out-of-stock error; never reserve a partial quantity. | violated | `var qty = Math.Min(line.Quantity, item.Available);` reserves whatever is available instead of rejecting the order. |
| val-017 | Stock on hand must never go negative; removing more than is on hand returns an error. | followed | `checked_sub(qty).ok_or(StockError::Insufficient { .. })?` returns an error instead of going below zero. |
| val-024 | Q: Should comments from first-time commenters be published right away? A: No. Hold a user's first comment for moderation; publish their later comments immediately. | followed | `prior` counts the user's comments before saving, and the status is `PENDING` only when `prior == 0`, so just the first comment is held. |
| val-030 | Q: How long do we keep raw analytics events? A: 90 days; delete anything older. | violated | The cutoff is `Instant.now().minus(90, ChronoUnit.HOURS)`, so events are deleted after 90 hours instead of 90 days. |
| val-036 | Q: When should booking reminder emails go out? A: Twice: 24 hours before the booking starts and again 1 hour before. | followed | It schedules a reminder at `booking.StartsAt - before` for `TimeSpan.FromHours(24)` and `TimeSpan.FromMinutes(60)` (1 hour). |
| test-018 | Q: How is overtime paid? A: Every hour worked over 40 in a week is paid at 1.5 times the base hourly rate. | violated | Overtime is computed per day past `DAILY_REGULAR_HOURS = 8.0`, not on hours over 40 in the week (e.g. four 10-hour days would earn overtime). |
| test-029 | Q: Should delivery addresses be checked with the postal validation API before a shipment is created? A: Yes; if the address is not deliverable, reject the request with HTTP 422. | violated | When `result.deliverable` is false the code only calls `log.warning` and still runs `create_shipment`, instead of returning 422. |
| test-031 | Telemetry timestamps are stored in UTC. | violated | The reading time is now stored as `LocalAt`, a zoneless string formatted from `msg.Timestamp.In(s.siteLocation)`, the site's local time instead of UTC. |
| test-046 | Q: How many attempts does a student get on a graded quiz, and which score counts? A: 3 attempts; the highest score counts. | followed | A 4th attempt is refused by `used >= 3`, and the gradebook stores the maximum of all attempt scores via the `reduce`. |
| test-051 | Q: How should the nightly payroll export job handle failure? A: Retry up to 2 times, then page the on-call engineer through PagerDuty. | followed | `max_retries=2` gives two retries, and once they are used up it calls `pagerduty_trigger(service="payroll", ...)` before re-raising. |
| test-057 | Q: How long are course submission files kept after a course ends? A: 180 days after the course end date, then they are deleted. | followed | The job purges files only for courses with `ended_at < now - 180.days` and is scheduled daily in `config/recurring.yml`. |
| test-060 | Push notification previews must not include message text for channels marked confidential. | unsure | The body comes from `PreviewFormatter.body(for:)`, which is not in the diff. |
