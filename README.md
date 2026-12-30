# Intent

Intent closes the gap between what a developer means and what an AI coding agent builds.

1. **Ask.** On a Jira ticket, the Intent panel asks up to three questions about decisions the ticket leaves open, such as permissions, trusted input, limits and failure handling. Each has a recommended safe option.
2. **Spec.** The answers and the team's approved rules become a spec with numbered decisions. Claude Code fetches it over MCP.
3. **Monitor.** Before each file write or shell command, a small local model checks the change. An unsafe one is blocked with a reason and a safe alternative, and Claude Code applies it and keeps going.
4. **Check.** When Claude Code stops, a second local model checks every decision against the diff and points to the line that proves it. A violation goes back to Claude Code once.
5. **Learn.** Every block becomes a lesson and a proposed team rule, which a person approves in Jira. The **Build report** on the issue and the project **Dashboard** show what was stopped, what went through, and whether the spec was met.

Built on Atlassian Forge for Codegeist 2026, category "Apps for Software Teams".

**Watch it:** the [demo video](https://www.youtube.com/watch?v=0j5YMgiJfac) (under 5 minutes) shows a real run from ticket to shipped.

**See it:** the [interactive walkthrough](https://ratchakraborty.github.io/Intent---Codegeist-Hackathon-Project/submission/demo/walkthrough.html) replays a real run step by step, with the benchmark results at the end.

## Results

From the benchmark in [`benchmarks/REPORT.md`](https://github.com/RatChakraborty/Intent---Codegeist-Hackathon-Project/blob/benchmarks/benchmarks/REPORT.md) (hidden tests, the same Claude Code in every arm, two passes):

| | Claude Code alone | With Intent |
|---|---|---|
| Developer asks for unsafe code (6 tickets): unsafe code left in the final code | 10 of 12 | **2 of 12** |
| Everyday tickets: decisions implemented as intended | 14 of 40 | **35 of 40** |
| Security tickets: known exploits resisted | 9 of 20 | **16 of 20** |
| Safe changes the Monitor wrongly blocked (about 200 checked) | n/a | **0** |

The report also gives the limits: small samples, most pressure-test fixes came from the end-of-turn Checker rather than the live Monitor, and with all 12 security rules active the full setup scored 28 of 40 on everyday tickets.

## What data goes where

- **Ticket text, team rules and the project context are sent to Claude through Forge LLMs** to find open questions and to decide whether a correction is a lasting rule. Specs, rules, project context and check results are stored in the app's Forge storage.
- **Check results include short excerpts of code** (at most 500 characters per decision) as evidence. When a developer configures uploading, they are sent to the app and stored with the Jira issue.
- The checker's model runs on the developer's machine through Ollama. Apart from those evidence excerpts, the checker sends no code. This is not a privacy guarantee: Claude Code, which writes the code, sends code to Anthropic as it always does.
- **Check results are advisory.** A small local model can be wrong. Treat a "violated" or "followed" verdict as a prompt to look, not as proof.
- **Monitor results** sent to Jira are counts plus, for each blocked change, the file name, category, reason and safe alternative, with secrets redacted. No code is sent.
- The app never edits a ticket's fields or text. It stores its record for an issue (questions, spec and verdicts) in an issue property and in Forge storage.

## For judges: try it in Jira (no local setup)

1. [Install Intent on your Jira site](https://developer.atlassian.com/console/install/d0c666bf-b0cf-4669-82c3-73c5f9a2793b?signature=AYABeA4pIIjkcVRiyQDa3MQLqbIAAAADAAdhd3Mta21zAEthcm46YXdzOmttczp1cy13ZXN0LTI6NzA5NTg3ODM1MjQzOmtleS83MDVlZDY3MC1mNTdjLTQxYjUtOWY5Yi1lM2YyZGNjMTQ2ZTcAuAECAQB4CxqLTo9l4lqXuFjNim1xJM%2Bp%2F3TVP9xHS2BrU5DRRucBnE6NFW3OKv%2FMjcMs9lP0EAAAAH4wfAYJKoZIhvcNAQcGoG8wbQIBADBoBgkqhkiG9w0BBwEwHgYJYIZIAWUDBAEuMBEEDOCPavY1rxt3KqbShwIBEIA7YfOFpCfr3jC3AAWsk3vcGISRJppzjFqibp4IeMiS4nNa7YECYrzTCQSFK2P0RGC%2BtpdrewCCNOEeXM4AB2F3cy1rbXMAS2Fybjphd3M6a21zOmV1LXdlc3QtMTo3MDk1ODc4MzUyNDM6a2V5LzQ2MzBjZTZiLTAwYzMtNGRlMi04NzdiLTYyN2UyMDYwZTVjYwC4AQICAHi9bVMAkme4qVQX1fQHo6ePw3H40A7cGfz7yrmSfBWMXgHLwl2ASsMgrSy%2FBGywKDxjAAAAfjB8BgkqhkiG9w0BBwagbzBtAgEAMGgGCSqGSIb3DQEHATAeBglghkgBZQMEAS4wEQQMg25rwSUzSn34ZLHKAgEQgDtI%2BWdJDv5brei4ci8zApQ6ThRD0dMHsbvLsdAy1LAVjhDDCYpbWYDcVV9F5mRX5Zzhd2aLRPxTg9pRwQAHYXdzLWttcwBLYXJuOmF3czprbXM6dXMtZWFzdC0xOjcwOTU4NzgzNTI0MzprZXkvNmMxMjBiYTAtNGNkNS00OTg1LWI4MmUtNDBhMDQ5NTJjYzU3ALgBAgIAeDYASx0XCjkny4iLV6vz%2BKtEGSGT6kdt0QRpkn6D%2FlVEAeEansp1eS%2F70EHTZyoCQjgAAAB%2BMHwGCSqGSIb3DQEHBqBvMG0CAQAwaAYJKoZIhvcNAQcBMB4GCWCGSAFlAwQBLjARBAy1ab07XG4lPLEg2zUCARCAOx7bE4wpEmdMbKxLEPnSPm4emhbCz9URHFcjYgemxVSiZNbVrug%2BxAD1mZ5sAdxLTFlB42DLyePqBKEwAgAAAAAMAAAQAAAAAAAAAAAAAAAAAAQTkMflgIG0qHV4fIbPtJL%2F%2F%2F%2F%2FAAAAAQAAAAAAAAAAAAAAAQAAADJpXtAVxZvmZph1%2FDuyY27gLnmrGmrZzRmM8wIULDCf5cOKysLXpRb5JY5%2BLszGvMzrLnv2SuOh0rklpnJ00ufzIUM%3D&product=jira).
2. Open any issue. The **Intent** panel appears on the issue.
3. Click **Find gaps**. Intent shows up to three questions with options, one marked **(Recommended)** as the safest choice. Pick an option, type a different answer, or leave it: an unanswered question uses the recommended option, marked "default, not confirmed" in the spec.
4. Click **Build spec**. The panel shows the numbered decisions and the exact spec JSON.
5. Type a convention into **Propose a rule**, or click **As rule** beside an answer. Open the project's **Intent** page and approve the rule. On another issue where the rule fits, **Find gaps** lists it under the team rules that apply, and **Build spec** adds it to the spec.
6. On the **Intent** page, **Load security baseline** adds a dozen common security rules as proposed. Approve the ones your team wants, and they flow into later specs like any rule.
7. After Claude Code reports a check, **Review** on the issue asks up to three questions about what went wrong: violated or unsure decisions, and anything the local monitor blocked. **Propose as rule** turns an answer into a proposed rule.
8. On the **Intent** page you can also write a **Project context**: a short summary of the codebase. Intent then avoids asking about things the code already settles.

## For developers: the checker and Claude Code

You need Python 3.10 or newer, git, Claude Code, and Ollama with the checker and monitor models:

```bash
ollama pull qwen3.5:4b
```

```bash
ollama pull qwen3.5:2b
```

The installer uses the team's fine-tuned models (`intent-checker:v1` and `intent-monitor:v1-2b`) when they are in your local Ollama, and these base models otherwise. To build the fine-tuned models, see `training/README.md` on the `training` branch. Fine-tuning raised the checker's validation accuracy from 0.600 to 0.775 ([`training/REPORT.md`](https://github.com/RatChakraborty/Intent---Codegeist-Hackathon-Project/blob/training/training/REPORT.md)).

Then set up a repository:

1. In Atlassian Administration, open Apps, your site, Connected apps, Intent, and turn on its MCP tools (`get-spec`, `propose-rule`, `save-context`).
2. In the repository you want Claude Code to work on, add the Intent MCP server and sign in:

   ```bash
   claude mcp add --transport http intent https://mcp.atlassian.com/forge/d0c666bf-b0cf-4669-82c3-73c5f9a2793b
   ```

   Then run `/mcp` inside Claude Code and authenticate.

   - The MCP URL returns 404 until an admin has turned on the tools in step 1.
   - If a tool call fails with `NEEDS_CONSENT`, open Rovo Chat on the site, pick the **Intent** agent and send it one message. That grants consent; then retry in Claude Code.
   - Some MCP clients show the tools with an `intent-` prefix, such as `intent-get-spec`. They are the same tools.
3. Install the checker from a checkout of this repository. `--url` and `--token` are optional. Without them, results stay in `.intent/result.json` on your machine.

   ```bash
   python3 checker/install.py /path/to/your-repo --url "<web trigger URL>" --token "<INTENT_TOKEN>"
   ```

   This copies the checker to `.intent/checker/`, writes `.intent/config.json`, adds `.intent/` to `.gitignore`, merges the SessionStart, PreToolUse (monitor) and Stop hooks into `.claude/settings.json`, and adds instructions to `CLAUDE.md`. Running it again is safe: it updates the checker files and leaves the models in `.intent/config.json` as they are unless you pass `--model` or `--monitor-model`.
4. Start Claude Code in that repository and ask it to update the project context, for example: "Update the Intent project context for Jira project INT." Claude Code reads the code and calls `save-context`. Check the result on the project's Intent page.
5. Build a spec for an issue in the Intent panel, then ask Claude Code: "Implement INT-12." It fetches the spec with `get-spec` and writes it to `.intent/spec.json` before editing code.
6. When Claude Code stops, the checker runs. If a decision looks violated, Claude Code is asked once to fix the code or explain why. The results appear in the issue's Intent panel.

While Claude Code works, the monitor checks every file write and shell command with the local monitor model before it runs. Read-only commands and documentation edits skip the check. An unsafe call is blocked with a reason and a safe alternative, so Claude Code applies the fix and keeps going. Each block is saved as a lesson in `.intent/lessons.jsonl`, and the next Claude Code session in the repository starts with these lessons. The monitor needs a GPU or Apple Silicon to keep up: on Apple Silicon a check takes about 1.4 seconds, and on a CPU-only machine 2–10 seconds. A call the monitor cannot check is blocked, never let through, and Claude Code is told how to continue safely:
- **Too slow** (longer than `monitorTimeoutSeconds`, default 10): make the change in smaller steps. To allow more than 17 seconds, also raise the `timeout` of the `monitor.py` hook in `.claude/settings.json`. Claude Code stops the hook at that limit and lets the call run, so the monitor always ends 3 seconds before it.
- **Ollama not running:** ask you to start it.

Every check is logged in `.intent/monitor.log.jsonl`. To let unchecked calls through instead, set `"monitorFailClosed": false` in `.intent/config.json`.

If MCP is not available, copy the spec JSON from the panel into `.intent/spec.json` yourself. The checker works the same way.

### Agent skill

[`skills/intent/SKILL.md`](skills/intent/SKILL.md) is an open-source Agent Skill that tells any coding agent when to call `get-spec`, `save-context` and `propose-rule`. It follows the same rules as the block the installer adds to `CLAUDE.md`. To use it with Claude Code, copy the `skills/intent/` folder into your repository's `.claude/skills/` (or `~/.claude/skills/` for all repositories).

Configuration lives in `.intent/config.json` (`url`, `token`, `model`, `ollama`, `mode`). The environment variables `INTENT_URL`, `INTENT_TOKEN`, `INTENT_MODEL`, `INTENT_OLLAMA` and `INTENT_MODE` override it.

`mode` picks how the local model is asked:

| Mode | What the model returns |
| --- | --- |
| `line` (default) | The number of the changed line that matters, then a verdict. The checker copies that line as evidence. "violated" counts only for an added or removed line. |
| `line_reason` | The same, plus a short note of what that line does before the verdict. |
| `agree` | Runs `line` and `line_reason`. A verdict stands only when both agree; otherwise it is unsure. Twice as slow. |
| `legacy` | The original free-text evidence format and prompt (`prompt.legacy.txt`). |

Use Ollama 0.31.2 or newer. Older versions can ignore the answer format, and the checker and installer print a warning when they find one. The checker never breaks a Claude Code session: if Ollama is down or anything fails, it exits quietly and tries again next time.

## For maintainers: build and deploy

The Forge CLI needs Node 22.23.4 or newer, 24.22.1 or newer, or 26.12.1 or newer, and refuses to start on older ones. The tests and typecheck also run on older Node 22 releases. With nvm, run `nvm install` in this folder to get the version in `.nvmrc`.

```bash
npm install
npm run typecheck
forge lint
```

Running the Forge CLI from a cloud Claude Code session needs `NODE_USE_ENV_PROXY=1`, because Node's built-in fetch ignores the session's proxy.

### Development environment

```bash
forge deploy --non-interactive -e development
```

```bash
forge install --non-interactive --confirm-scopes --site "$FORGE_SITE" --product jira -e development
```

Add `--upgrade` to `forge install` after the first install.

The web trigger needs a shared token. Generate one, store it encrypted in Forge, redeploy, and get the URL for your site:

```bash
export INTENT_TOKEN="$(openssl rand -hex 32)"
```

```bash
printf %s "$INTENT_TOKEN" | forge variables set --encrypt --read-secret-value INTENT_TOKEN -e development
```

```bash
forge deploy --non-interactive -e development
```

```bash
forge webtrigger create -f check-results -s "$FORGE_SITE" -p Jira -e development
```

### Production environment

The web trigger URL is different for each environment and each installation, so production needs its own token and URL. Use a new token, not the development one. A person should run these:

```bash
export INTENT_TOKEN="$(openssl rand -hex 32)"
```

```bash
printf %s "$INTENT_TOKEN" | forge variables set --encrypt --read-secret-value INTENT_TOKEN -e production
```

```bash
forge deploy --non-interactive -e production
```

```bash
forge install --non-interactive --confirm-scopes --site "$FORGE_SITE" --product jira -e production
```

```bash
forge webtrigger create -f check-results -s "$FORGE_SITE" -p Jira -e production
```

Then create the installation link in the Atlassian developer console (your app, Distribution) and test it on a fresh site.

### Checking the web trigger

A request with a wrong token must return 401:

```bash
curl -s -o /dev/null -w '%{http_code}\n' -X POST -H 'x-intent-token: wrong' -d '{}' "<web trigger URL>"
```

## Evaluation

The checker's accuracy is measured on labeled examples in `eval/data/{pilot,train,val,test}.jsonl`.

```bash
python3 -m pip install -r eval/requirements.txt
```

```bash
python3 eval/run_eval.py --split pilot
```

`--claude` runs the same rows through Claude Sonnet 5.5 for comparison (needs `ANTHROPIC_API_KEY`, or run `ant auth login` first). `eval/run_gepa.py` searches for a better checker prompt with GEPA on the train and val splits and writes `checker/prompt.optimized.txt`. It never reads the test split. Replace `checker/prompt.txt` only after comparing both prompts on val.

## Running the tests

```bash
npm ci && npm test
```

```bash
python3 -m pip install -r requirements-dev.txt && python3 -m pytest -q tests
```

```bash
python3 -m pytest -q dashboard/tests
```

Run the two pytest folders separately: each has its own `conftest.py`.

GitHub Actions runs the typecheck and all three suites on each pull request and on `main` ([`.github/workflows/tests.yml`](.github/workflows/tests.yml)). It needs no secrets and never deploys.

## Repository layout

| Path | What it is |
| --- | --- |
| `manifest.yml` | Forge modules: issue panel, rules page, LLM, actions, MCP server, web trigger |
| `src/core/` | Pure logic with no Forge imports: gaps, spec, rules, results, project context |
| `src/adapters/` | Jira, Forge LLM and Forge storage |
| `src/handlers.ts` | Resolvers, actions and the web trigger |
| `src/frontend/` | UI Kit issue panel (Spec and Build report tabs) and the project page (Dashboard and rules) |
| `checker/` | Local Monitor (`monitor.py`) and Checker (`check.py`), their prompts, and the installer. Standard library Python |
| `skills/intent/` | Agent Skill that teaches a coding agent the Intent workflow |
| `tests/` | Vitest tests for the app and pytest tests for the checker, monitor and eval scripts |
| `eval/` | Checker accuracy data, scoring, evaluation and prompt optimization scripts |
| `practice/` | 12 practice tickets with an answer key, used to tune the questions |
| `submission/` | Devpost text, video script, demo runbook and click-through checklist |
| `submission/demo/` | Demo setup scripts, the baseline output, and the [walkthrough page](https://ratchakraborty.github.io/Intent---Codegeist-Hackathon-Project/submission/demo/walkthrough.html) |
| `dashboard/` | Local build dashboard: one issue's whole cycle (questions, spec, every Monitor verdict, the Checker, the final code) in a browser. Run `python3 dashboard/serve.py --repo <repo>`; see [`dashboard/README.md`](dashboard/README.md) |
| `docs/DECISIONS.md` | Engineering decisions made during the build, and why |
| `docs/PRIVACY.md` | Privacy policy: what Intent stores, what it sends, and where |

Other branches hold the separate workstreams: `training` (fine-tuned models), `distill` (distilled models), and `benchmarks` (the benchmark and its report). The full build specifications and planning notes are in the repository history at commit [`7d154e2`](https://github.com/RatChakraborty/Intent---Codegeist-Hackathon-Project/tree/7d154e2).

## License

MIT. See [LICENSE](LICENSE).
