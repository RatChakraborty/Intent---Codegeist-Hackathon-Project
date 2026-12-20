# Intent build dashboard

A local page that shows one Jira issue's whole Intent cycle: the ticket and context, the questions and answers, the spec, every tool call the Monitor stopped or let through, the Checker's verdicts, how much of the agreed intent and of Claude's code ended up in the final diff, and the lessons learned. It updates every 2 seconds while Claude Code works.

## Run

In a repository where Intent is installed (`python3 checker/install.py <repo>` has run, so there is a `.intent/` folder):

```bash
python3 path/to/dashboard/serve.py --repo .
```

It prints a link such as `http://127.0.0.1:8765/?t=…` and opens it. Options: `--port` (default 8765, tries the next 10 if busy), `--no-open`, `--issue DEMO-1`.

To show the Jira ticket, the questions with their recommended options, and the project context, set:

```bash
export JIRA_SITE=https://one-atlas-ywfp.atlassian.net JIRA_EMAIL=you@example.com JIRA_API_TOKEN=…
```

Without them, the page works from the local `.intent/` files.

**Re-run check** runs the installed Checker on the current working tree through Ollama. Its result is shown only on the page: it writes nothing and uploads nothing.

Needs Python 3.10+ and nothing else. No build step, and the page loads nothing from the internet.

## Security

Binds to 127.0.0.1 only; every API call needs the random token from the printed link; requests with another `Host` are refused (DNS rebinding); strict CSP; all text is inserted as text, never as HTML. The web trigger URL and token in `.intent/config.json` never reach the page. Each of these is a test in `tests/test_server_security.py`.

## Tests

```bash
python3 -m pytest dashboard/tests -q
```

`tests/test_ui.py` needs Playwright (`pip install playwright && python3 -m playwright install chromium`) and saves screenshots of each section to `screenshots/`.

## Screenshots (test fixture, 1280×720)

| | |
|---|---|
| ![Summary](screenshots/demo-1/summary.png) | ![Timeline](screenshots/demo-1/timeline.png) |
| ![Monitor](screenshots/demo-1/monitor.png) | ![Checker](screenshots/demo-1/checker.png) |
| ![Code](screenshots/demo-1/code.png) | ![Questions](screenshots/demo-1/questions.png) |
