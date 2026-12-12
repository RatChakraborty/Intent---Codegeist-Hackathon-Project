# Status

Updated 2026-12-12.

All code for phases 0 to 5 and ADDENDUM part A is written and checked locally. **None of it has run in Forge yet.** The build container had no Atlassian login, no registered Forge app, no Jira site, no Ollama, and no push access to GitHub. Every item under "Untested" needs a person to deploy first. Phase 6 (Rovo agent) is not started: it is only for after phases 0 to 5 are verified on a real site.

## Blocked: a person needs to do these, in order

1. **Push access.** `git push` to `RatChakraborty/Intent---Codegeist-Hackathon-Project` returned 403: the Claude GitHub App has no access to the repository. The commits are on branch `claude/magical-ramanujan-fvh67o` in the build session only. Install the app on the repository (or reconnect GitHub in claude.ai settings) so the branch can be pushed.
2. **SPEC section 2 setup.** `forge login`, a development site with Rovo and a Jira project `INT` with one ticket, Ollama with `qwen3.5:4b`, and the Forge MCP server for Claude Code.
3. **Register the app.** No `forge create` output existed, so `manifest.yml` has a placeholder `app.id`. Run this in the repository. It writes the real id.

   ```bash
   forge register intent
   ```

4. **Deploy and install (development).**

   ```bash
   npm install
   ```

   ```bash
   forge lint
   ```

   ```bash
   forge deploy --non-interactive -e development
   ```

   ```bash
   forge install --non-interactive --confirm-scopes --site "$FORGE_SITE" --product jira -e development
   ```

5. **Web trigger token.** Follow "Development environment" in README.md: generate `INTENT_TOKEN`, set it encrypted, redeploy, and run `forge webtrigger create -f check-results ...`. Then check that a wrong token gets 401 with the `curl` in README.md.
6. **Turn on the MCP tools in Atlassian Administration.** Open Apps, your site, Connected apps, Intent, and switch on the MCP tools, including the new `save-context` tool. Every newly added tool must be switched on there, or Claude Code will not see it.
7. **Model ids.** On the first Find gaps click, watch `forge logs -e development`. If Forge rejects `claude-sonnet-5-5` or `claude-haiku-5-5`, change `GAPS_MODEL` in `src/core/gaps.ts` and `RULE_MODEL` in `src/core/rules.ts` to ids that Forge LLMs lists. The logs also show the time Find gaps takes (`[findGaps] ... ms`). If it is regularly over 18 seconds, tell the build session (SPEC 5.6).
8. **Checker model.** Check once that the installed `qwen3.5:4b` (GGUF, not `-mlx`) returns schema-valid JSON:

   ```bash
   curl -s http://localhost:11434/api/chat -d '{"model":"qwen3.5:4b","stream":false,"think":false,"format":{"type":"object","properties":{"verdict":{"type":"string","enum":["followed","violated","unsure"]},"evidence":{"type":"string"}},"required":["verdict","evidence"]},"messages":[{"role":"user","content":"Decision: rows are limited to 100. Changes: +LIMIT = 500. Answer with verdict and evidence."}]}'
   ```

H1 (panel loads and the model call works) is now checked by clicking **Find gaps**. The phase 0 test button was removed in phase 1, as the spec asks.

## H4 checklist (after deploying)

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
- [ ] `curl` to the web trigger with a wrong token returns 401.

## Works (checked in the build container)

- `npm run typecheck` passes.
- The manifest passes the Forge CLI 16.1.0 validators offline (`forge lint` itself needs a login).
- Pure functions (gaps filtering, spec building, ADF flattening, report parsing) give the expected output on hand-made inputs.
- Handlers, run once in plain Node with Forge storage, Jira and LLM mocked (scratch check, not committed): propose, approve, find gaps with rules and context, save spec with rule filtering, get state, web trigger 200/401/404/405/409, the `get-spec` action, the agent-proposed rule (owner `agent`, scope `project`), and `save-context` (bad key, oversized text writes nothing, missing and forbidden projects give the same error, blank `setContext` deletes, a payload `projectKey` is ignored).
- Checker, in a scratch git repository with a local stand-in for the Ollama API: a deliberate violation is caught and blocks once; an unchanged diff is skipped; `stop_hook_active: true` never blocks; Ollama down gives `checker error:` results and a retry next time; lock files, binary files, `.intent/`, `.claude/` and `CLAUDE.md` are left out; a file over 50,000 characters marks the run incomplete.
- Installer: running it twice leaves one copy of each hook and one `CLAUDE.md` block.
- `run_eval.py` and the GEPA adapter run end to end against the stand-in API with scratch data.

## Untested

- Everything inside Forge: deploy, UI Kit rendering, Forge LLM calls and model ids, storage queries, `asUser` permission checks, MCP tools, the web trigger URL.
- The real `qwen3.5:4b` model, its accuracy and its speed.
- `run_eval.py --claude` and `run_gepa.py` with real APIs. No labeled data exists yet: `eval/data/` is written by the test session.
- Supplied tests: none exist in the repository yet.

## Before submission

- Production deploy, with a new `INTENT_TOKEN` (commands in README.md). A person runs it.
- Turn on the MCP tools for the production installation in Atlassian Administration.
- Add `app.rovo` metadata to the manifest once the Forge CLI accepts it (required from January 5, 2027; see DECISIONS.md).
