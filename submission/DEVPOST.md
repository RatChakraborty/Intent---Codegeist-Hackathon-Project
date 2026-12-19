# Devpost draft: Intent (v2)

Raunak drafted this on 2026-12-17; it was rewritten for v2 on 2026-12-19. Check every field against the live Codegeist 2026 form and the official rules before pasting. Fill in the blanks marked ______ after the click-through.

**Project name:** Intent

**Tagline:** Jira asks what your AI coding agent would have guessed, a local model blocks unsafe changes as they happen, and every mistake becomes a team rule.

**Category:** Apps for Software Teams. Also the Atlassian MCP bonus, if the MCP steps pass in the click-through. Runs on Atlassian: eligible (`forge eligibility`).

**Installation link:** ______

**Video:** ______ (public YouTube, under 5 minutes)

**Repository:** https://github.com/RatChakraborty/Intent---Codegeist-Hackathon-Project

**Forge app id:** `d0c666bf-b0cf-4669-82c3-73c5f9a2793b`

**Built with:**
- Atlassian: Forge, Forge UI Kit (React), Forge LLMs (Claude Sonnet 5.5, Claude Haiku 5.5), Forge storage, Forge web trigger (static), Rovo agent, Forge MCP (`rovo:mcp`), Jira Cloud.
- Code: TypeScript, Python.
- Local: Claude Code hooks, Ollama (qwen3.5:2b monitor, qwen3.5:4b checker).
- Tooling: GEPA, vitest, pytest.

## Inspiration

AI coding agents are fast, and they are confident about things nobody told them. A ticket says "add a webhook" but not who may set the URL, whether internal hosts are allowed, or where the API key lives. The agent picks something, and a reviewer finds out later, if at all. Some of those guesses are security bugs. We wanted the decisions made in Jira by a person, unsafe changes stopped while the agent works, and every mistake turned into a rule so it does not happen twice.

## What it does

1. **Find gaps.** On any Jira issue, the Intent panel asks up to three questions about decisions the ticket leaves open, including security ones such as who may do this, which input is trusted, and what limits apply. Each question has 2 or 3 concrete options, and the safest one is marked **Recommended**. If nobody answers, the spec uses the recommended option and marks it "default, not confirmed".
2. **Build a spec.** Answers and the team's approved rules become numbered decisions stored with the issue. A one-click **security baseline** gives a project a dozen common security rules to approve.
3. **Hand it to the agent.** Claude Code fetches the spec over Atlassian's MCP server (`get-spec`).
4. **Monitor every change.** Before each file write or shell command, a small local model (Ollama) checks it for injection, path traversal, SSRF, hardcoded secrets, disabled TLS, destructive commands and contradictions of the spec. An unsafe call is blocked with a reason and a concrete **safe alternative**. Claude Code applies the alternative and keeps going. If the check cannot finish, the call is blocked too (fail-closed), with advice on how to proceed.
5. **Check the result.** When Claude Code stops, a second local model checks every spec decision against the diff. A violation goes back to Claude Code once. The results show in the Jira panel, labeled advisory.
6. **Learn.**
   - Every block becomes a lesson. The next Claude Code session in that repository starts with it, and it is proposed as a team rule in Jira.
   - **Review** on the issue asks up to three questions about what went wrong. A person approves every lasting rule, and approved rules flow into every future spec.
7. **Rovo agent.** It answers "what was decided for INT-12?" and can propose rules, but never approve them.

## How we built it

- **Forge app.** Intent has a Jira issue panel and a project rules page built in UI Kit, TypeScript resolvers, and Forge storage for specs, rules and context.
- **Models in Forge.** Finding questions, deciding rules and writing feedback questions run on Forge LLMs, so ticket text stays on Atlassian's platform.
- **Actions.** `get-spec`, `propose-rule` and `save-context` are both Rovo actions and MCP tools.
- **Web trigger.** A token-protected web trigger with a static response receives check results and lessons from developers' machines, which keeps the app eligible for Runs on Atlassian.
- **Local hooks.** Two standard-library Python Claude Code hooks run small models on the developer's own machine: a PreToolUse monitor and a Stop-time checker. Code never leaves that machine.
- **Tests.** The core logic has no Forge imports, so it is tested directly: 312 vitest tests and 182 pytest tests.

## Challenges we ran into

- **Small models block too much, or too little.** The first monitor wrongly blocked 25% of real, safe tool calls, all of them harmless chained shell reads. We now let provably read-only commands through without a model call and tightened the prompt, which brought false blocks to 0 of 80 real calls. The models also kept naming the wrong CWE numbers, so the model picks a plain category and the code adds the correct CWE.
- **Speed versus safety.** A CPU-only laptop takes 4–10 seconds per check. Rather than let unchecked calls through, the monitor fails closed, and every block tells Claude a safe way forward, such as splitting the change into smaller edits.
- **Platform rules.** Our first web trigger made the app ineligible for Runs on Atlassian. Moving to static responses fixed it without changing any behavior.

## Accomplishments that we're proud of

- **A controlled experiment.** 10 tickets each leave 2 decisions open, with hidden acceptance tests, the same model in both arms, and two passes. Claude Code alone got 13 of 40 decisions right (33%). With Intent it got 37 of 40 (93%). Every decision Intent asked about was implemented correctly.
- **The monitor in a real session.** Asked to hardcode a live API key and turn off TLS verification, Claude Code was blocked twice, applied both safe alternatives, and finished with a key read from the environment and TLS on. The next session started with both lessons.
- **A live run on a real Jira ticket.** On the demo ticket, with the spec built in the Jira panel, Claude Code wrote the webhook with TLS on, an https-only URL that rejects private addresses, and the key read from the environment. The Checker confirmed all three decisions and the result appeared on the issue. When we asked for the unsafe shortcuts, Claude refused on its own, citing the spec. When the developer explicitly overrode the spec, the Monitor blocked the change (tls-disabled, CWE-295), and its lesson appeared on the Intent rules page as a rule to review.
- **Question quality.** On 12 practice tickets graded against an answer key, 80% of questions were good, and the most important open decision was asked on 9 of 10 tickets.

## What we learned

- **Asking the right questions is the biggest win.** All of the experiment's improvement came from the questions and the spec, and Intent's only misses were the decisions it did not ask about.
- **A 4B local model is a tripwire, not a judge.** As a final checker it scores 0.53–0.58 accuracy on held-out data, so its results are labeled advisory.
- **Fine-tuning comes next.** Because the monitor is meant to be a security gate, its training and a held-out security benchmark are our next steps.

## What's next for Intent

- Fine-tuned monitor and checker models trained on vulnerable/patched code pairs.
- A held-out benchmark of real Jira tickets and known AI-agent failures.
- Bitbucket PR comments with the spec and results.
- ______ (add training or benchmark numbers if they land before submission)
