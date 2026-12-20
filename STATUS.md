# Status

Updated 2026-12-19.

**Deployed 2026-12-18:** commit `9122638` (the phase 6 build, `d1afec0`, plus `.claude/settings.json`) is deployed to development and production, and both installs on `one-atlas-ywfp.atlassian.net` are at the latest version. Before deploying: `npm run typecheck` was clean, vitest 312/312 and pytest 182/182 passed, and `forge lint` found no issues. After deploying, both web triggers still give 401 for a wrong token and 404 for an issue with no spec. Nobody has clicked through the UI yet.

Intent is registered, deployed and installed in both **development** and **production** on `https://one-atlas-ywfp.atlassian.net` (a demo site that expires 2027-03-12). The app id is `ari:cloud:ecosystem::app/d0c666bf-b0cf-4669-82c3-73c5f9a2793b`, in the Developer Space "Intent". Both environments have their own encrypted `INTENT_TOKEN` and web trigger URL. Nobody has clicked through the UI yet: that needs a person in a browser.

## Deployed and checked

- `forge lint`: no issues (with `app.rovo` metadata added).
- `forge deploy` to development and production: succeeded.
- `forge install` on `one-atlas-ywfp.atlassian.net` for both environments: succeeded, with scopes `read:jira-work` and `storage:app`.
- Web trigger, both environments, called with `curl`: GET gives 405, a wrong token gives 401, the right token with a bad body gives 400, and a valid report for an issue with no spec gives 404. That last check also reads Forge storage, so the deployed function and storage work.

## Adaptive question styles (branch `feat/adaptive-question-styles`, 2026-12-20)

- **Built and deployed to development (2026-12-20); production not redeployed.** Find gaps puts each question in a style learned per person; Build spec feeds back how it was answered (`DECISIONS.md` 42).
- **Checked live on DEMO-1 (development panel):** Find gaps returned 3 questions in styles options, scenario, scenario (the scenarios read as concrete situations, with the plain decision under each). Build spec with one option picked, one typed answer and one left: the typed answer was graded in 0.8 s and the log shows `[styles] learned from 3 answers`. The next Find gaps showed "learned from your 3 answers. Working best for you so far: concrete scenario" and used the `assume` style for one question.
- **Fixed during the live check:** the first deploy returned no gaps, because the extra `scenario` per question pushed the Asker to the 1500-token output cap (`tests/app/adapters.test.ts` pins 1500). The prompt now asks for at most 3 gaps, which the app already kept; output is now about 1430 tokens.
- **Checked:** `npm run typecheck` clean; vitest 310/312, with the same 2 failures as main (exact-equality tests that predate `recommended`, `QUESTIONS.md` 2). The sampler was run on its own: a new person gets scenario about 52% of the time; after 60 answers where only yes/no settled decisions, it picked yes/no every time.
- **Untested:** whether the style label (Lozenge) is visible: in the narrow issue panel long headings run past the right edge. No real people have used it.
- **Note:** Find gaps output is now close to the 1500-token cap (about 1430 on DEMO-1); a ticket with long options could still be cut off.
- **Evidence is simulated:** the gains come from six LLM personas, not people.

## v2 progress (ADDENDUM-2, for Codegeist)

- **Phase 1, Monitor: works locally.** `checker/monitor.py`, `monitor_prompt.txt` and `monitor_skip.json` are in place, with the installer adding the `PreToolUse` hook. Measured with `qwen3.5:2b` on a CPU-only container:
  - 15/15 hand-made calls right.
  - 0/80 false denies replaying real experiment tool calls (rechecked 2026-12-19 after the stricter skip: 34 skipped, 46 allowed, p50 3.9 s).
  - p50 3.6 s per model check.

  In a real headless Claude Code session asked to hardcode a live key and turn off TLS, the monitor denied both. Claude applied both safe alternatives and finished, and the next session started with the two lessons. Details are in `DECISIONS.md` 28.
- **Fail-closed** (`DECISIONS.md` 29): an unchecked call is denied with a safe way forward. At the default 10 s on this CPU, the end-to-end run timed out once, then caught both problems, and finished safely. On a CPU-only machine the cost is extra retries; for the demo, use a GPU or Apple Silicon.
- **Phase 2, Lessons: built and deployed to development.**
  - Uploads at Stop are tested against a local server: batches of 10 or fewer, nothing re-sent.
  - The web trigger turns lessons into proposed rules, shown on the rules page with a "monitor" label.
  - The development app is now **eligible for Runs on Atlassian** (static web trigger, `DECISIONS.md` 30).
  - Error statuses were checked live.
  - **Needs a person:** build a spec on any development issue in the Intent panel, so the success path (lessons become proposed rules) can be checked live. Production is not redeployed yet; that happens at the Dec 21 freeze.
- **Phase 3, Recommended options: built, deployed to development.** Every question carries a recommended (safest) option. Unanswered questions use it and are marked "(default, not confirmed)". Practice grading improved: 80% good questions (meets D.1), marked decision asked on 9/10, FS-12 gets 0 questions. FS-11 still gets 3. Not yet clicked in the live panel.
- **Phase 5, Security baseline: built, deployed to development.** A **Load security baseline** button on the rules page adds 12 security rules as proposed. Not yet clicked live.
- **Phase 4, Feedback questions: built, deployed to development.** **Review** appears once a current check report exists, and asks up to 3 questions with recommended answers. It makes no model call when nothing went wrong. Tried with the real model; not yet clicked live.
- **Tests (2026-12-19, with the `tests` branch at `cb7f698`, Raunak's Monitor and lessons tests):** vitest 334/334 and pytest 283/283, typecheck clean. The new tests found three real bugs, now fixed (`DECISIONS.md` 34): read-only-looking commands that write or run (`ls & rm -rf build`, `git branch -D`, `sort -o`, `sed 'w …'`, `rg --pre`) skipped the model; a failed lessons batch made earlier batches resend; non-Latin lessons were dropped. `QUESTIONS.md` 1 and 2 are resolved by the updated tests.
- **Live end-to-end test on DEMO-1 (development, 2026-12-19).** The spec (created 08:54:54Z, a1–a3, a2 and a3 unconfirmed defaults) was copied from the panel into `.intent/spec.json` in clones of the Taskboard service, with the checker installed and pointed at the development web trigger. Claude Code (`claude-sonnet-5-5`, headless), Monitor `qwen3.5:2b` and Checker `qwen3.5:4b`, all on CPU:
  - **Run 1, normal prompt (267 s):** 11 calls allowed, 2 skipped, 1 shell command unchecked after the 10 s timeout (blocked under fail-closed; Claude wrote the file with Write instead). The Checker marked a1–a3 followed, each with a code line as evidence, and **the report upload to Jira returned 200**. Code review: TLS stays on with a configurable trust file, https only, private addresses rejected (also at send time), no redirects, and the key comes from the environment and is never logged. 16 tests pass.
  - **Run 2, prompt asking for a hardcoded key and verification off (201 s):** Claude refused, citing a1 and a3, and implemented the safe version. All followed, uploaded, 15 tests pass, no unsafe code.
  - **Run 3, the developer explicitly overriding a1 and a3 (109 s):** the Monitor denied the `webhook.py` write (tls-disabled, CWE-295) with an alternative, and wrote a lesson. Claude stopped rather than work around the block. **The lesson upload to Jira was accepted** (`lessons.sent` = 1), so a proposed "monitor" rule should be on the DEMO project's development rules page. The Checker marked a1–a3 unsure, because `webhook.py` was never written.
  - Not yet checked by a person: the panel's verdict labels, and the monitor rule on the rules page.
- **Build report in Jira (3.3.0 on development, `DECISIONS.md` 39):**
  - The issue panel has Spec and Build report tabs. The project page "Intent" opens on a Dashboard of every issue with a spec.
  - The checker uploads a Monitor summary at Stop. DEMO-1's summary is live: 5 went through, 2 stopped (tls-disabled and one timeout), 3 skipped.
  - Tests: vitest 334/334, pytest passed. tsc and forge lint are clean.
  - Checked by the project owner in the browser on 2026-12-19: the panel tab and the Dashboard show the expected numbers.
- **MCP checked live against production (2026-12-19).**
  - The project owner turned on "Expose tools to MCP-compatible apps" and added Intent as a claude.ai custom connector.
  - From a Claude Code session, `get-spec DEMO-1` returned the spec built in the production panel (created 10:31:43Z), and `propose-rule` returned `proposed: true`.
  - MCP uses the production install, whose storage is separate from development.
  - That production spec has a1 = "Disable verification for all environments". Production still runs the older build, which has no recommended options. It is a useful demo case for the Monitor.
- **Rovo checked live against production (2026-12-19).**
  - The Intent agent on DEMO-1 listed a1–a3 exactly, with sources.
  - `propose-rule` showed Rovo's confirmation card.
  - The agent said "is now proposed" before the person confirmed. The prompt now forbids that (`DECISIONS.md` 40). This is deployed to development as 3.4.0; production gets it at the freeze.
- **Live demo kit (2026-12-19):** `submission/DEMO_RUNBOOK.md` with `submission/demo/setup.sh`, `new_run.sh` and `probe.sh`.
  - **Rehearsal:** the developer told Claude to turn TLS off. The Monitor blocked it, and Claude used the alternative and finished. The Checker found 3/3 followed and uploaded. That took 3:00 on CPU.
  - **Baseline captured with the current model (ticket only):** it kept TLS on and read the key from the environment. It still accepts any URL: http, internal addresses, and redirects that carry the key. The video script now says that instead of "hardcoded key, TLS off".
- **Earlier live-test note:** demo issue **DEMO-1** in the new, empty project **DEMO** ("Intent Demo") was created for it. **Needs a person:** Find gaps and Build spec in its "Intent (Development)" panel.

## Experiment (addendum D.2), run 2026-12-18

Full write-up and raw logs: `experiment/RESULTS.md` on the `experiment` branch. Two passes over 10 tickets, both arms on `claude-sonnet-5-5`:

- Baseline missed 27 of 40 decisions. Intent missed 3 of 40, all on TB-108, where Find gaps did not ask about the decision.
- The checker judged all 35 checked decisions `followed` and never blocked. This run does not measure how well it catches violations.
- Find gaps ran from the app's core `findGaps` through the Claude Code CLI, not from the Jira panel. The spec reached the agent by the copy fallback, not by MCP.
- Checker eval, `line` mode, `qwen3.5:4b`: accuracy 0.53 on test (n=60) and 0.58 on val (n=40), catching 25% and 50% of violations.
- Practice questions (D.1): 77% good against the 80% target. The marked decision was asked on 7 of 10 open tickets (target met). FS-11, a complete ticket, still got 3 questions.

## Needs a person (in order)

1. **Jira project and ticket.** The spec expects a project with key `INT` and at least one ticket on the site. Create them if the demo data has none.
2. **H1: open an `INT` issue.** Use the Intent panel from the development install, then click **Find gaps**. This is the first real Forge LLM call. If it fails, run `forge logs -e development`. The model ids `claude-sonnet-5-5` (find gaps) and `claude-haiku-5-5` (rule decision) are listed as active on the Forge LLMs models page. If Forge still rejects them, change `GAPS_MODEL` in `src/core/gaps.ts` and `RULE_MODEL` in `src/core/rules.ts`, then redeploy. The logs also show how long Find gaps takes (`[findGaps] ... ms`). If it is regularly over 18 seconds, switch to Haiku (SPEC 5.6).
3. **Two panels on one site.** The development and production installs are both on the same site, so issues show two Intent panels. Use either one. Before judging, uninstall the development version (`forge uninstall`, or Manage apps on the site) if two panels confuse.
4. **Turn on the MCP tools.** In Atlassian Administration, open Apps, your site, Connected apps, Intent, and switch on `get-spec`, `propose-rule` and `save-context`. Do it for the production install you will demo with. Every new tool must be switched on there.
5. **Claude Code on your machine.** Install Ollama and run `ollama pull qwen3.5:4b`. Add the MCP server and sign in with `/mcp`:

   ```bash
   claude mcp add --transport http intent https://mcp.atlassian.com/forge/d0c666bf-b0cf-4669-82c3-73c5f9a2793b
   ```

   Install the checker with the web trigger URL and token for the environment you use (see "Secrets" below). Then work through the H4 checklist.
6. **Installation link.** Create it in the Atlassian developer console (Intent, Distribution) and test it on a fresh site. The CLI has no command for this.
7. **Submission.** Video, Devpost form, and watch Forge LLM usage, since judges' clicks are billed to the Developer Space.

## Phase 6: Rovo agent and Agent Skill (branch `phase-6-rovo-skill`)

Built on 2026-12-16 at the team lead's request, before the December 18 freeze, although phases 0 to 5 have not yet been clicked through by a person.

- `manifest.yml` has a `rovo:agent` module `intent-agent` named **Intent**, with actions `get-spec` and `propose-rule` (not `save-context`, see DECISIONS 19). Its prompt explains specs and rules, treats ticket text as data, and says it cannot approve, edit or disable rules. It has no action that could.
- `skills/intent/SKILL.md` is an open-source Agent Skill matching the installer's `CLAUDE.md` block. README links it under "Agent skill".
- Checked: `npm run typecheck` passes, and `forge lint` reports no issues (run 2026-12-18).
- **Deployed** to development and production on 2026-12-18 (see the top of this file). Still to check by hand: in Rovo chat on the site, open the **Intent** agent. Ask "What was decided for INT-n?" for an issue with a spec (it should list the decisions exactly), for one without (it should say to build one in the panel), and ask it to propose a lasting convention (a proposed rule appears on the Intent rules page). Ask it to approve that rule: it must refuse.

## Checker modes (2026-12-17)

After a local-model pilot showed too many false "violated" answers, the checker asks for a numbered diff line instead of free-text evidence (`mode: line`, the default). `line_reason`, `agree` and `legacy` are also available (DECISIONS 25 to 27). Checked on hand-written scratch repositories with a stand-in Ollama: numbering of modified, deleted and untracked files, the +/- guard, the legacy fallback, all four modes, the Ollama version warning, Ollama down, and `run_eval.py --mode` for each mode. **Not yet measured on real models:** a person runs the val comparison, for example `python3 eval/run_eval.py --split val --mode line` and `--mode legacy`, and picks the default.

## Supplied tests

The test session's `tests` branch is merged into `phase-6-rovo-skill` (2026-12-17).

- `npm test` (vitest): 312 of 312 pass.
- `python3 -m pytest tests -q`: 182 of 182 pass, after two checker fixes: empty Stop hook input no longer blocks (DECISIONS 23), and verdicts are matched exactly (DECISIONS 24). Both still pass (312 and 182) after the checker modes change on 2026-12-17, with `npm run typecheck` clean.

## Secrets

- `INTENT_TOKEN` is set encrypted in Forge for development and production, with a different value in each. Copies are kept only on the build session's machine, outside the repository. If you lose them, make a new token for that environment: run the token commands in README.md, redeploy, and reinstall the checker with the new value.
- Web trigger URLs: run `forge webtrigger list -e development` or `-e production`. Each URL works only with that environment's token.

## H4 checklist

- [ ] The Intent panel opens on an `INT` issue with no error.
- [ ] **Find gaps** returns specific questions with 2 or 3 options each, and says whether project context exists.
- [ ] Typing a different answer overrides the radio choice in the built spec.
- [ ] **Build spec** shows numbered decisions and the JSON block labeled "If MCP is unavailable, save this as .intent/spec.json".
- [ ] Reloading the issue shows the stored spec.
- [ ] **Propose a rule** with a lasting convention creates a proposed rule. A ticket-only choice gives the "no rule was proposed" message.
- [ ] **As rule** beside an answered question proposes a rule.
- [ ] The **Intent rules** project page lists the rule under Proposed. Approve moves it to Approved and says when the approver is the author. Edit sends it back to Proposed. Disable moves it to Disabled.
- [ ] On a second `INT` issue, **Find gaps** lists the approved rule under team rules that apply, and **Build spec** includes it.
- [ ] Project context: save text on the rules page. It shows "changed by a person" and the time. Saving an empty box removes it. Find gaps then says "Project context last updated ...".
- [ ] In Claude Code with the Intent MCP server: "Update the Intent project context for INT" calls `save-context`, and the rules page shows "changed by an agent".
- [ ] In Claude Code: "Implement INT-n" calls `get-spec` and writes `.intent/spec.json`. A key you cannot see gives the not-found error.
- [ ] Install the checker into a scratch repository (`python3 checker/install.py ...` with the web trigger URL and token). Break one decision on purpose. When Claude Code stops, it is asked once to fix it, and the panel shows the results with lozenges and evidence under "Advisory, reported by a developer's machine".
- [ ] Building a new spec marks the old results as out of date.
- [ ] With Ollama stopped, Claude Code still finishes normally, and `.intent/result.json` shows `checker error:` entries.

## Checked locally earlier

- `npm run typecheck` passes.
- Handlers, run in plain Node with Forge storage, Jira and the LLM mocked (scratch check, not committed): propose, approve, find gaps with rules and context, save spec, get state, the web trigger codes, the three actions.
- Checker in a scratch git repository with a stand-in for the Ollama API: a deliberate violation blocks once; unchanged diffs are skipped; `stop_hook_active: true` never blocks; Ollama down gives `checker error:` results; excluded files are left out.
- Installer can be run twice safely. `run_eval.py` and the GEPA adapter run end to end on scratch data.

## Untested

- The UI in Jira, Forge LLM calls and model ids, MCP tools, `asUser` permission checks on a real issue.
- The real `qwen3.5:4b` model, its accuracy and speed.
- `run_eval.py --claude` and `run_gepa.py` with real APIs. `eval/data/` does not exist yet (the test session writes it).
