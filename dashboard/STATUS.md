# Dashboard status

Updated 2026-12-19 (Pacific).

## Works (tested on the fixture repository)

- **D1:** server on 127.0.0.1 with token, host check and security headers; overview from local files; Summary and Monitor sections.
- **D2:** timeline (calls grouped, each block its own entry), questions and decisions, Checker section with history, code view per file with blocked lines marked.
- **D3:** A.5 metrics with unit tests; Stopped cards show Fixed, Blocked code is in the final diff, or Not retried.
- **D4:** Re-run check through the installed `check.py`, in the background, with elapsed time; says when Ollama is down. Tested only with Ollama down so far.
- **D5:** Jira ticket (ADF to text) and `intent-trace` (context, questions with Recommended, answers, feedback). Tested against recorded responses, not live Jira yet.
- **D6:** polling every 2 s with ETag/304, Building/Idle pill, warnings.
- **D8 (stretch):** project context tab: draft from the repository, save through the web trigger. Save is tested against a fake trigger only.
- `python3 -m pytest dashboard/tests -q`: 41 passed, including every A.7 security item and the Playwright UI test.

## Not yet checked

- **Real-run check (A.8):** not done. Needs Ollama models pulled (`qwen3.5:2b`, `qwen3.5:4b`), Jira credentials in the environment, and a Claude Code run on DEMO-1 in a scratch repository.
- **D4** with a real model, **D5** against live Jira, **D8** against the real web trigger.
- **D7** polish and README screenshots from a real run (current screenshots are from the test fixture).
