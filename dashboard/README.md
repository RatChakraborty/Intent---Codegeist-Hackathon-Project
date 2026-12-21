# Intent build dashboard

A local, read-only web page that shows one Jira issue's whole Intent cycle: the ticket and project context, the questions and answers, the spec, every tool call the Monitor stopped or let through, the Checker's verdicts, and how much of Claude's code ended up in the final diff. It updates every 2 seconds while Claude Code works, and it can re-run the Checker on the current code.

Design: Part A of the distillation and dashboard spec, in the repository history at commit `7d154e2`. Decisions made while building it are in [`DECISIONS.md`](DECISIONS.md).

## Run it

In a repository where Intent is installed (`checker/install.py` has run, so there is a `.intent/` folder):

```bash
python3 path/to/dashboard/serve.py --repo .
```

It prints a link such as `http://127.0.0.1:8765/?t=<token>` and opens it. Use that link: the token is required for every API call, and the page drops it from the address bar once loaded.

Options: `--port` (default 8765, tries the next 10 if busy), `--issue KEY` (default: the issue in `.intent/spec.json`), `--no-open`.

Python 3.10+ only, no packages, no build step. The page loads nothing from the internet.

**Jira (optional).** To show the ticket from Jira, the questions with their options and Recommended marks, the answers, the project context and the review questions, set:

```bash
export JIRA_SITE=https://one-atlas-ywfp.atlassian.net JIRA_EMAIL=you@example.com JIRA_API_TOKEN=...
```

Without them, the page works from local files and says which parts need Jira.

**Re-run check** needs Ollama running with the Checker model from `.intent/config.json`. It shows the new verdicts next to the stored ones and writes nothing: no `result.json`, no `checks.jsonl`, no upload.

**Project context.** The Project context section can draft a summary from the repository and save it to Jira through the Intent web trigger in `.intent/config.json`. The browser never sees that URL or token. Nothing is sent until you click Save.

## What each figure means

| Figure | Meaning |
|---|---|
| Intent coverage | Decisions marked followed in the latest Checker run for the current spec, out of all decisions. "Not checked yet" when no run matches the spec. |
| Stopped | Calls the Monitor blocked (`deny`) plus calls it could not check in time and so blocked (`unchecked`, fail-closed), with how many Claude then fixed. |
| Went through | Calls the Monitor checked and allowed, plus quick passes (read-only commands, tests, docs) that needed no model call. |
| Agent code kept | Of the distinct lines Claude added in allowed file changes, the share that is in the final diff. |

A stopped change is **Fixed** when none of its lines are in the final diff and a later allowed change touched the same file, **Blocked code is in the final diff** when some of its lines are (review those, marked red in the code view), and **Not retried** otherwise. Boilerplate lines (imports, comments, short `return` lines) are not matched (`DECISIONS.md` 3).

## Screenshots

From a real run on 2026-12-20 (`STATUS.md`): Intent installed in a small webhook service, the real Monitor (`qwen3.5:2b`) and Checker (`qwen3.5:4b`) hooks through Ollama, on CPU.

![Summary and timeline](screenshots/top-1280x720.png)
![Monitor](screenshots/monitor.png)
![Checker](screenshots/checker.png)
![Questions and decisions](screenshots/questions.png)
![Code](screenshots/code.png)

## Tests

```bash
python3 -m pytest dashboard/tests -q
```

38 tests: metrics, ADF conversion, reading `.intent/` files (cut-off lines, old rows, missing files), the Jira source against a local stand-in, the security checklist (loopback only, token, Host check, path traversal, headers, secrets never in any response, context write), and a Playwright test that loads the page, checks every section and that `<script>` text shows as text, and saves `screenshots/fixture-*.png` (not committed). The UI test uses `google-chrome` if present, or set `DASHBOARD_CHROME`.

## Files

`serve.py` server, `sources.py` files/git/Jira, `metrics.py` A.5 metrics, `adf.py` Jira descriptions to text, `static/` the page, `tests/`.
