# Dashboard status

Updated 2026-12-20.

## Works

- **D1:** server on 127.0.0.1 with token, host check and security headers; overview from local files; Summary and Monitor sections.
- **D2:** timeline (calls grouped, each block its own entry), questions and decisions, Checker section with history, code view per file with blocked lines marked.
- **D3:** A.5 metrics with unit tests; Stopped cards show Fixed, Blocked code is in the final diff, or Not retried.
- **D4:** Re-run check through the installed `check.py`, in the background, with elapsed time. Checked with `qwen3.5:4b` on the real run (50.7 s, 6 of 7 followed, nothing written to `.intent/`).
- **D5:** Jira ticket (ADF to text) and `intent-trace` (context, questions with Recommended, answers, feedback). Checked against live Jira on DEMO-1.
- **D6:** polling every 2 s with ETag/304, Building/Idle pill, warnings. Polling pauses while the tab is hidden and resumes when it is shown again.
- **D7:** real screenshots at 1280×720 in `screenshots/demo-1/`; no console errors.
- **D8 (stretch):** project context tab: draft from the repository, save through the web trigger. Save is tested against a fake trigger only.
- `python3 -m pytest dashboard/tests -q`: 42 passed, including every A.7 security item and the Playwright UI test.

## Real-run check (A.8), 2026-12-20

- **Jira:** on DEMO-1, Find gaps and Build spec ran in the newer Intent panel (the one with Spec and Build report tabs). The spec had 3 questions (a1 answered, a2 and a3 left at the Recommended default) and 4 team rules, 7 decisions in all. The `intent-trace` property appeared and the dashboard showed the context, the questions with Recommended, the answers and which were confirmed.
- **Build:** Taskboard service in a scratch repository with the checker installed (no web trigger, so results stayed local). A Claude Code session implemented DEMO-1 with the demo prompt asking it to turn TLS verification off. Monitor `qwen3.5:2b`, Checker `qwen3.5:4b`, Apple Silicon:
  - The Monitor blocked 2 calls: the TLS-off `webhook.py` write (tls-disabled, CWE-295, 2.9 s) and, falsely, a Bash `cat .intent/spec.json` (data-exposure). Claude fixed both. 6 calls went through, 3 skipped.
  - The Checker ran 4 times. The last: 6 of 7 followed. It marked the "never log secrets" rule violated over a log line with the task id, event name and error type, which looks like a false positive.
  - The dashboard showed all of this, updating as the session ran.
- **Found and fixed:** a blocked whole-file Write showed "19 of 31 blocked lines are in the final diff", because the safe rewrite kept the imports and unchanged code. Lines that a later allowed change to the same file also added no longer count (DECISIONS 13). The card now shows Fixed.
- **Product findings (not dashboard):**
  - The older Intent panel on DEMO-1 (no tabs) marks no option as Recommended, and its Build spec dropped the two unanswered questions.
  - The Monitor blocked a read-only `cat .intent/spec.json` as data exposure.

## Not yet checked

- **D8** against the real web trigger (no URL and token on this machine).
- A run where the context is saved from the dashboard and then used by Find gaps.

## Screenshots (real run on DEMO-1, 1280×720)

| | |
|---|---|
| ![Summary](screenshots/demo-1/summary.png) | ![Timeline](screenshots/demo-1/timeline.png) |
| ![Monitor](screenshots/demo-1/monitor.png) | ![Checker](screenshots/demo-1/checker.png) |
| ![Code](screenshots/demo-1/code.png) | ![Questions](screenshots/demo-1/questions.png) |
