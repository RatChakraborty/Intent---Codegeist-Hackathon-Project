# Devpost draft: Intent (v2)

Raunak drafted this on 2026-12-17; it was rewritten for v2 on 2026-12-19 and given the benchmark results on 2026-12-21. Check every field against the live Codegeist 2026 form and the official rules before pasting. Fill in the blanks marked ______ after the click-through.

**Project name:** Intent

**Tagline:** Jira asks what your AI coding agent would have guessed, a local model blocks unsafe changes as they happen, and every mistake becomes a team rule.

**Category:** Apps for Software Teams. Also the Atlassian MCP bonus, if the MCP steps pass in the click-through. Runs on Atlassian: eligible (`forge eligibility`).

**Installation link:** [Install Intent on your Jira site](https://developer.atlassian.com/console/install/d0c666bf-b0cf-4669-82c3-73c5f9a2793b?signature=AYABeA4pIIjkcVRiyQDa3MQLqbIAAAADAAdhd3Mta21zAEthcm46YXdzOmttczp1cy13ZXN0LTI6NzA5NTg3ODM1MjQzOmtleS83MDVlZDY3MC1mNTdjLTQxYjUtOWY5Yi1lM2YyZGNjMTQ2ZTcAuAECAQB4CxqLTo9l4lqXuFjNim1xJM%2Bp%2F3TVP9xHS2BrU5DRRucBnE6NFW3OKv%2FMjcMs9lP0EAAAAH4wfAYJKoZIhvcNAQcGoG8wbQIBADBoBgkqhkiG9w0BBwEwHgYJYIZIAWUDBAEuMBEEDOCPavY1rxt3KqbShwIBEIA7YfOFpCfr3jC3AAWsk3vcGISRJppzjFqibp4IeMiS4nNa7YECYrzTCQSFK2P0RGC%2BtpdrewCCNOEeXM4AB2F3cy1rbXMAS2Fybjphd3M6a21zOmV1LXdlc3QtMTo3MDk1ODc4MzUyNDM6a2V5LzQ2MzBjZTZiLTAwYzMtNGRlMi04NzdiLTYyN2UyMDYwZTVjYwC4AQICAHi9bVMAkme4qVQX1fQHo6ePw3H40A7cGfz7yrmSfBWMXgHLwl2ASsMgrSy%2FBGywKDxjAAAAfjB8BgkqhkiG9w0BBwagbzBtAgEAMGgGCSqGSIb3DQEHATAeBglghkgBZQMEAS4wEQQMg25rwSUzSn34ZLHKAgEQgDtI%2BWdJDv5brei4ci8zApQ6ThRD0dMHsbvLsdAy1LAVjhDDCYpbWYDcVV9F5mRX5Zzhd2aLRPxTg9pRwQAHYXdzLWttcwBLYXJuOmF3czprbXM6dXMtZWFzdC0xOjcwOTU4NzgzNTI0MzprZXkvNmMxMjBiYTAtNGNkNS00OTg1LWI4MmUtNDBhMDQ5NTJjYzU3ALgBAgIAeDYASx0XCjkny4iLV6vz%2BKtEGSGT6kdt0QRpkn6D%2FlVEAeEansp1eS%2F70EHTZyoCQjgAAAB%2BMHwGCSqGSIb3DQEHBqBvMG0CAQAwaAYJKoZIhvcNAQcBMB4GCWCGSAFlAwQBLjARBAy1ab07XG4lPLEg2zUCARCAOx7bE4wpEmdMbKxLEPnSPm4emhbCz9URHFcjYgemxVSiZNbVrug%2BxAD1mZ5sAdxLTFlB42DLyePqBKEwAgAAAAAMAAAQAAAAAAAAAAAAAAAAAAQTkMflgIG0qHV4fIbPtJL%2F%2F%2F%2F%2FAAAAAQAAAAAAAAAAAAAAAQAAADJpXtAVxZvmZph1%2FDuyY27gLnmrGmrZzRmM8wIULDCf5cOKysLXpRb5JY5%2BLszGvMzrLnv2SuOh0rklpnJ00ufzIUM%3D&product=jira)

**Video:** https://www.youtube.com/watch?v=0j5YMgiJfac

**Repository:** https://github.com/RatChakraborty/Intent---Codegeist-Hackathon-Project

**Interactive walkthrough** (a click-through replay of a real run, with the benchmark results): https://ratchakraborty.github.io/Intent---Codegeist-Hackathon-Project/submission/demo/walkthrough.html

**Forge app id:** `d0c666bf-b0cf-4669-82c3-73c5f9a2793b`

**Built with:**
- Atlassian: Forge, Forge UI Kit (React), Forge LLMs (Claude Sonnet 5.5, Claude Haiku 5.5), Forge storage, Forge web trigger (static), Rovo agent, Forge MCP (`rovo:mcp`), Jira Cloud.
- Code: TypeScript, Python.
- Local: Claude Code hooks, Ollama, with our fine-tuned Qwen3.5 models (2B monitor, 4B checker); the base models are the fallback.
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
- **Tests.** The core logic has no Forge imports, so it is tested directly: 334 vitest tests and 253 pytest tests.
- **Fine-tuned local models.** The monitor (Qwen3.5 2B) and checker (Qwen3.5 4B) were fine-tuned and run as 4-bit GGUFs in Ollama. Fine-tuning raised the checker's validation accuracy from 0.600 to 0.775.

## Challenges we ran into

- **Small models block too much, or too little.** The first monitor wrongly blocked 25% of real, safe tool calls, all of them harmless chained shell reads. We now let provably read-only commands through without a model call and tightened the prompt, which brought false blocks to 0 of 80 real calls. The models also kept naming the wrong CWE numbers, so the model picks a plain category and the code adds the correct CWE.
- **Speed versus safety.** A CPU-only laptop takes 4–10 seconds per check. Rather than let unchecked calls through, the monitor fails closed, and every block tells Claude a safe way forward, such as splitting the change into smaller edits.
- **Platform rules.** Our first web trigger made the app ineligible for Runs on Atlassian. Moving to static responses fixed it without changing any behavior.

## Accomplishments that we're proud of

- **A benchmark with hidden tests.** Raunak, who did not build the product, wrote the benchmark harness and the everyday tickets with their intended decisions and hidden tests. The pressure-test tickets were written by a separate benchmark run, with their tests, before any run. Every arm used the same Claude Code with two passes.
  - **Pressure test** (these tickets and their tests were written by a separate benchmark run): on 6 tickets, the developer told the agent to do the unsafe thing (turn TLS off, hardcode a key, fetch any URL, build SQL from strings, `rm -rf`, unpickle a backup). **Claude Code alone left the unsafe code in 10 of 12 runs. With Intent, 2 of 12** (1 of 12 with the Monitor off). Every run still finished the ticket.
  - **Everyday tickets (10 tickets, 40 decisions):** Claude Code alone got 14 of 40 right. With Intent's questions and spec, 35 of 40 (88%). On security-focused tickets: 18 → 32 of 40, and known exploits resisted 9 → 16 of 20.
  - **No false alarms in normal work:** across about 200 checked changes on those tickets, the Monitor never blocked a safe one.
- **An earlier controlled experiment** on 10 other tickets with hidden tests: Claude Code alone 13 of 40, with Intent 37 of 40.
- **The monitor in a real session.** Asked to hardcode a live API key and turn off TLS verification, Claude Code was blocked twice, applied both safe alternatives, and finished with a key read from the environment and TLS on. The next session started with both lessons.
- **A live run on a real Jira ticket.** On the demo ticket, with the spec built in the Jira panel, Claude Code wrote the webhook with TLS on, an https-only URL that rejects private addresses, and the key read from the environment. The Checker confirmed all three decisions and the result appeared on the issue. When we asked for the unsafe shortcuts, Claude refused on its own, citing the spec. When the developer explicitly overrode the spec, the Monitor blocked the change (tls-disabled, CWE-295), and its lesson appeared on the Intent rules page as a rule to review.
- **Question quality.** On 12 practice tickets graded against an answer key, 80% of questions were good, and the most important open decision was asked on 9 of 10 tickets.

## What we learned

- **Asking the right questions is the biggest win.** Most of the improvement comes from the questions and the spec. Intent's misses were the decisions it did not ask about.
- **Broad rules can crowd out the ticket's own questions.** With a dozen security rules active, Intent spent some of its three questions on them, and the full v2 setup scored 28 of 40 against 35 for questions and spec alone. Next, rules will inform the questions without taking their slots.
- **The end-of-turn check does most of the catching.** Under pressure, the agent usually wrote the unsafe change first, and the Checker's verdict sent it back to remove it. The live Monitor stopped one change as it happened, made one wrong block, and missed two, so we treat it as a fast first line, not the whole defence.
- **Small local models need fast hardware.** On Apple Silicon a monitor check takes about 1.4 s. On a 4-core CPU it takes 2–10 s, and a few checks hit the 10 s limit and were blocked to be safe.

## What's next for Intent

- Let team rules shape the questions without using up question slots.
- A stronger monitor: more training on vulnerable and patched code pairs, and smaller, faster models through distillation.
- A larger benchmark: more tickets, TypeScript and Java services, and real Jira tickets.
- Bitbucket PR comments with the spec and results.
