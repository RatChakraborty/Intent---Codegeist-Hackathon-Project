# Click-through checklist (person in a browser)

Prepared 2026-12-17 (late). Do these in order on `https://one-atlas-ywfp.atlassian.net`. Tick each box. If a step fails, note the exact error and the time, then run `forge logs -e <env> --since 15m` from `~/intent/build`.

Before you start, have open in your terminal: `cd ~/intent/build && forge login` (once; `forge lint` and `forge logs` need it).

## 0. Deploy phase 6 (needs the user's go-ahead)

`origin/main` already points at the phase-6 commit (`d1afec0`), but the deployed app is the phase 0-5 build. Phase 6 is not live until these run:

- [ ] `forge lint` shows no errors (the `app.rovo` schema warning is known, DECISIONS 21)
- [ ] `forge deploy --non-interactive -e development`
- [ ] `forge install --upgrade --non-interactive --site one-atlas-ywfp.atlassian.net --product jira -e development`
- [ ] Same two commands with `-e production`
- [ ] If the upgrade asks for new scopes, accept them on the site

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

## 3. Rules

- [ ] In **Propose a rule**, type a lasting convention ("All list endpoints paginate at 50 items"). A proposed rule is created
- [ ] Type a ticket-only choice ("Use blue for this button"). You get the "no rule was proposed" message
- [ ] Click **As rule** beside an answered question. It proposes a rule
- [ ] Open the project sidebar, **Intent rules**. The rules are under Proposed
- [ ] **Approve** one. It moves to Approved and notes when the approver is the author
- [ ] **Edit** it. It goes back to Proposed. Approve again
- [ ] **Disable** another. It moves to Disabled
- [ ] Open INT-2, **Find gaps**. The approved rule is listed under team rules that apply. **Build spec** includes it

## 4. Project context

- [ ] On **Intent rules**, paste the practice context into **Project context**, Save. It shows "changed by a person" and a time
- [ ] **Find gaps** on an issue says "Project context last updated ..."
- [ ] Save an empty box. The context is removed. Paste it back

## 5. Admin: switch on the MCP tools

- [ ] admin.atlassian.com, Apps, your site, Connected apps, Intent (production), switch on `get-spec`, `propose-rule`, `save-context`

## 6. Claude Code + checker (H4)

- [ ] `ollama list` shows `qwen3.5:4b` (it does on the Mac)
- [ ] `claude mcp add --transport http intent https://mcp.atlassian.com/forge/d0c666bf-b0cf-4669-82c3-73c5f9a2793b`, then `/mcp` in Claude Code and sign in
- [ ] In a scratch repo (use `~/intent/experiment`, copy it first): `python3 ~/intent/build/checker/install.py ...` with the production web trigger URL (`forge webtrigger list -e production`) and token
- [ ] "Update the Intent project context for INT". It calls `save-context`; the rules page shows "changed by an agent"
- [ ] "Implement INT-1". It calls `get-spec` and writes `.intent/spec.json`
- [ ] Ask for a key that doesn't exist (INT-999). You get the not-found error
- [ ] Make Claude break one decision on purpose. At Stop, it is asked once to fix it
- [ ] The Jira panel shows results with lozenges and evidence under "Advisory, reported by a developer's machine"
- [ ] Build a new spec on that issue. Old results are marked out of date
- [ ] `ollama stop qwen3.5:4b` and quit Ollama. Claude Code still finishes; `.intent/result.json` has `checker error:` entries

## 7. Rovo agent (phase 6, after step 0)

- [ ] Rovo chat on the site, open the **Intent** agent
- [ ] "What was decided for INT-1?" lists the decisions exactly
- [ ] Same question for an issue without a spec: it says to build one in the panel
- [ ] "Propose a rule: every API error returns a JSON body with a code field." A proposed rule appears on Intent rules
- [ ] "Approve that rule." It must refuse

## 8. Installation link

- [ ] developer.atlassian.com/console, Intent, Distribution, enable sharing, copy the installation link: ______
- [ ] Open it on a fresh free Jira site (or a teammate's) and install. Repeat section 2 there with no local setup

## 9. Before submitting

- [ ] Check Forge LLM usage in the developer console. Judges' clicks are billed to the Developer Space
- [ ] Repo is public, or judges have access
