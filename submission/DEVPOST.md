# Devpost draft: Intent

Draft 2026-12-17. Check every field against the live Codegeist 2026 form and official rules before pasting. Fill the blanks marked ______ after the click-through.

**Project name:** Intent

**Tagline (short):** Jira asks the questions your AI coding agent would have guessed, then checks that the code kept the answers.

**Category:** Apps for Software Teams (plus the Atlassian MCP bonus, if the MCP steps pass in the click-through)

**Installation link:** ______

**Video:** ______ (public YouTube, under 5 minutes)

**Repository:** https://github.com/RatChakraborty/Intent---Codegeist-Hackathon-Project

**Forge app id:** `d0c666bf-b0cf-4669-82c3-73c5f9a2793b`

**Built with:** Atlassian Forge, Forge UI Kit (React), Forge LLMs (Claude Sonnet 5.5, Claude Haiku 5.5), Forge storage, Forge web trigger, Rovo agent, Forge MCP (rovo:mcp), Jira Cloud, TypeScript, Python, Claude Code, Ollama (qwen3.5:4b), GEPA, vitest, pytest

## Inspiration

AI coding agents are fast, and they're confident about things nobody told them. A Jira ticket says "add stock adjustments" but not who may make them, what happens with a negative count, or whether an audit row is written. The agent picks something, the reviewer finds out later, and the decision is lost in a PR thread. We wanted those decisions made in Jira, by a person, before the code exists.

## What it does

- **Find gaps.** On any Jira issue, the Intent panel asks up to three questions about decisions the ticket leaves open (limits, edge cases, failure handling, permissions), each with 2 or 3 concrete options.
- **Build a spec.** The answers, plus the team's approved rules, become a spec of numbered decisions stored with the issue.
- **Hand it to the agent.** Claude Code fetches the spec over Atlassian's MCP server (`get-spec`). Without MCP, you can copy the JSON into the repo.
- **Check the result.** When Claude Code stops, a hook runs a small local model through Ollama that checks each decision against the diff. A violation goes back to Claude Code once. The results show in the Jira panel, labeled advisory.
- **Remember what lasts.** Answers and corrections that should apply beyond one ticket become proposed team rules. A person approves, edits or disables them on the project's Intent rules page, and approved rules are applied to future tickets.
- **Project context.** Claude Code can save a short summary of the codebase (`save-context`) so Intent doesn't ask about things the code already settles.
- **Rovo agent.** An Intent agent in Rovo chat answers "what was decided for INT-12?" and can propose rules. It cannot approve them.

## How we built it

Intent is a Forge app. It has a Jira issue panel and a project page built in UI Kit, resolvers in TypeScript, and specs, rules and context in Forge storage. Question finding and rule decisions run on Forge LLMs, so ticket text never leaves Atlassian's platform for a third-party server. Three Forge actions (`get-spec`, `propose-rule`, `save-context`) are exposed both as Rovo agent actions and as MCP tools. A token-protected web trigger receives the checker's results. The core logic has no Forge imports, which let us test it directly: 312 vitest tests for the app and 182 pytest tests for the checker and installer.

The checker is a Python Claude Code Stop hook. It numbers every changed line and asks the local model for a verdict per decision plus the exact line that proves it. It never blocks twice, and it fails open if Ollama is down.

## Challenges we ran into

- Small local models were too eager to say "violated". We changed the checker from free-text evidence to quoting a numbered diff line, and measured four prompt modes on a labeled validation set.
- The Forge LLM, Rovo and MCP modules are new. Several manifest details differed from what the docs implied, so we kept a running decisions log.
- Keeping the trust boundary honest: ticket text is treated as data in every prompt, the Rovo agent has no action that could approve a rule, and the README states where code and text actually go.

## Accomplishments that we're proud of

- The full loop runs from question to spec, code, check and rule inside Jira, with a person approving every lasting rule.
- We built a real evaluation instead of a demo number: labeled train/val/test splits, a scorer that penalizes missed violations, and a GEPA prompt-optimization script that never touches the test split.

## What we learned

Measured on 40 validation examples with qwen3.5:4b, the line-quoting checker scores 0.53 accuracy and catches 50% of real violations, with 19% false flags at a median of 5.4 s per decision. The older free-text mode raised far fewer false alarms (6%) but answered "unsure" 62% of the time. A 4B local model is a useful tripwire, not a judge, so the panel labels every result advisory. ______ (update with final mode / test-split numbers if rerun)

## What's next for Intent

GEPA-optimized checker prompts, a larger local model option, Bitbucket PR comments with the spec and results, and measured before/after numbers from our 10-ticket experiment. ______ (replace with experiment results if run)
