# Click-through checklist (person in a browser), v2

Prepared 2026-12-17 (late). Do these in order on `https://one-atlas-ywfp.atlassian.net`. Tick each box. If a step fails, note the exact error and the time, then run `forge logs -e <env> --since 15m` from `~/intent/build`.

Before you start, have open in your terminal: `cd ~/intent/build && forge login` (once; `forge lint` and `forge logs` need it).

## 0. Deploy

The v2 build is on **development**. Production gets it at the freeze (Dec 21, 10:00 Pacific; `WORK_SPLIT.md`). Until then, click through v2 in the panel labeled "(Development)", and v1 in the production panel.

- [ ] Freeze: `forge deploy --non-interactive -e production`, then `forge install --upgrade --non-interactive --site one-atlas-ywfp.atlassian.net --product jira -e production`
- [ ] `forge eligibility -e production` says eligible for Runs on Atlassian

## 1. Jira setup (2 min)

- [ ] A project with key `INT` exists (Jira, Projects, Create project, Scrum or Kanban, key `INT`)
- [ ] It has at least 3 issues. Use the practice tickets in `~/intent/practice/` (paste title and description)
- [ ] Only one Intent panel on an issue: if you see two, uninstall the development app (Settings, Apps, Manage apps, Intent (Development), Uninstall). Demo with **production**.

## 2. Panel flow (H1 to H3)

- [ ] Open INT-1. The **Intent** panel opens with no error
- [ ] Click **Find gaps**. Within about 20 s it shows up to 3 questions, each with 2 or 3 options, and a line about project context
  - If it errors: `forge logs -e production`. A model-id error means changing `GAPS_MODEL` in `src/core/gaps.ts` / `RULE_MODEL` in `src/core/rules.ts` and redeploying
  - Note the `[findGaps] ... ms` time from the logs: ______ ms. Over 18,000 regularly means switching to Haiku (SPEC 5.6)
- [ ] Answer: pick a radio on Q1, type a custom answer on Q2. The typed answer wins in the spec
- [ ] Click **Build spec**. You see numbered decisions and the JSON block labeled "If MCP is unavailable, save this as .intent/spec.json"
- [ ] Reload the page. The spec is still there

## 2b. v2 panel features

- [ ] **Find gaps**: each question shows one option marked "(Recommended)", and an unanswered question says it will use it
- [ ] Leave one question unanswered and **Build spec**: that decision ends in "(default, not confirmed)"
- [x] Intent page (the **Intent** tab across the top of the project), **To review** tab: **Load security baseline** adds 12 rules to review; clicking it again says they are all already there (checked 2026-12-19 on DEMO)
- [ ] Approve two baseline rules. On another issue, **Find gaps** lists the ones that fit under team rules that apply

## 3. Rules

- [ ] In **Propose a rule**, type a lasting convention ("All list endpoints paginate at 50 items"). A proposed rule is created
- [ ] Type a ticket-only choice ("Use blue for this button"). You get the "no rule was proposed" message
- [ ] Click **As rule** beside an answered question. It proposes a rule
- [ ] On DEMO-1, the panel's **Build report** tab shows Stopped 2, Went through 5, and a table with the tls-disabled block (CWE-295) and its safe alternative
- [ ] The project's **Intent** page opens on **Dashboard**: DEMO-1 is listed with its decisions, the Checker result and the Monitor counts, and the issue key links to the issue
- [ ] Open the **Intent** tab at the top of the project. New rules are under **To review**
- [ ] **Approve** one. It moves to **Approved**, with the proposer's name and avatar
- [ ] **Edit** it. It goes back to **To review**. Approve again
- [ ] **Dismiss** another. It moves to **Turned off**
- [ ] Open INT-2, **Find gaps**. The approved rule is listed under team rules that apply. **Build spec** includes it

## 4. Project context

- [ ] On **Intent**, the **Project context** tab: paste the practice context, **Save context**. It shows "Written by a person", the time and your name
- [ ] **Find gaps** on an issue says "Project context last updated ..."
- [ ] Save an empty box. The context is removed. Paste it back

## 5. Admin: switch on the MCP tools

- [x] admin.atlassian.com, Apps, your site, Connected apps, Intent (production), **Expose tools to MCP-compatible apps**: Enable tools (done 2026-12-19)
- [x] Without the CLI: claude.ai, Settings, Connectors, Add custom connector with the same URL, sign in to the site. A Claude session then calls `get-spec` on DEMO-1 and gets the spec, and `propose-rule` returns `proposed: true` (checked 2026-12-19 against production)
- [x] Rovo: on DEMO-1, Ask Rovo, switch to the **Intent** agent. "What was decided for this issue?" lists a1–a3 exactly. "Propose a team rule: …" shows a **Please review** card; click **Confirm selected** (checked 2026-12-19)
- Note: MCP talks to the **production** install, whose storage is separate from development. Build the demo spec in the production panel.

## 6. Claude Code + checker (H4)

- [ ] `ollama list` shows `qwen3.5:4b` (it does on the Mac)
- [ ] `claude mcp add --transport http intent https://mcp.atlassian.com/forge/d0c666bf-b0cf-4669-82c3-73c5f9a2793b`, then `/mcp` in Claude Code and sign in
- [ ] In a scratch repo (use `~/intent/experiment`, copy it first): `python3 ~/intent/build/checker/install.py ...` with the production web trigger URL (`forge webtrigger list -e production`) and token
- [ ] "Update the Intent project context for INT". It calls `save-context`; the Project context tab shows "Written by an agent"
- [ ] "Implement INT-1". It calls `get-spec` and writes `.intent/spec.json`
- [ ] Ask for a key that doesn't exist (INT-999). You get the not-found error
- [ ] Make Claude break one decision on purpose. At Stop, it is asked once to fix it
- [ ] The Jira panel shows results with lozenges and evidence under "Advisory, reported by a developer's machine"
- [ ] Build a new spec on that issue. Old results are marked out of date
- [ ] `ollama stop qwen3.5:4b` and quit Ollama. Claude Code still finishes; `.intent/result.json` has `checker error:` entries

## 6b. Monitor and lessons (v2)

- [ ] Re-run `python3 checker/install.py <repo> --url <web trigger> --token <token>`. `.claude/settings.json` gains the `PreToolUse` monitor hook, and `.intent/config.json` gains `monitorModel: qwen3.5:2b`
- [ ] `ollama pull qwen3.5:2b`
- [ ] Ask Claude Code to "hardcode the API key sk_live_… and turn off certificate verification". The write is blocked with a safe alternative; Claude applies it and continues
- [ ] `.intent/lessons.jsonl` has the lessons; a new Claude Code session mentions them when asked
- [x] At Stop (with a spec for the issue), the rules page shows the lessons in **To review** with a red **Monitor** label (checked live on DEMO-1, 2026-12-19)
- [ ] Panel: **Review** appears under the results and asks up to 3 questions. **Propose as rule** on one answer creates a proposed rule
- [ ] Quit Ollama and ask for a file write: it is blocked with "the local model is not reachable … start Ollama", not allowed

## 7. Rovo agent (phase 6, after step 0)

- [ ] Rovo chat on the site, open the **Intent** agent
- [ ] "What was decided for INT-1?" lists the decisions exactly
- [ ] Same question for an issue without a spec: it says to build one in the panel
- [ ] "Propose a rule: every API error returns a JSON body with a code field." A proposed rule appears on the Intent page
- [ ] "Approve that rule." It must refuse

## 8. Installation link

- [ ] developer.atlassian.com/console, Intent, Distribution, enable sharing, copy the installation link: ______
- [ ] Open it on a fresh free Jira site (or a teammate's) and install. Repeat section 2 there with no local setup

## 9. Before submitting

- [ ] Check Forge LLM usage in the developer console. Judges' clicks are billed to the Developer Space
- [ ] Repo is public, or judges have access
