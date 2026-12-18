# Demo video script (target 4:00, hard limit under 5:00)

Order follows ADDENDUM D.5. Record at 1080p with browser zoom at 125%, and close other tabs. Use a fresh `INT` ticket that has real open decisions, for example "Add stock adjustment endpoint". Practice once before recording.

| Time | On screen | Say (roughly) |
| --- | --- | --- |
| 0:00-0:20 | Title card: "Intent: decide in Jira, check in code" | "AI agents write code fast, and they guess at whatever the ticket doesn't say. Intent makes those decisions explicit in Jira and checks the code kept them." |
| 0:20-0:55 | **Bare ticket.** Terminal: fresh Claude Code in the experiment repo, "Implement INT-n" from the ticket text alone. Then show the diff: e.g. no audit row, negative stock allowed | "Here's Claude Code with just the ticket. It works, but it made three decisions nobody asked for." |
| 0:55-1:40 | **Questions.** Jira issue, Intent panel, **Find gaps**. Show 3 questions with options and the "Project context last updated" line. Pick options, type one custom answer, **Build spec** | "Intent reads the ticket, our approved team rules and a summary of the codebase, and asks only what's still open. Answers become numbered decisions." |
| 1:40-2:20 | **Spec over MCP.** Claude Code: "Implement INT-n". Show the `get-spec` tool call and `.intent/spec.json` | "Claude Code pulls the spec through Atlassian's MCP server, so the decisions travel with the task." |
| 2:20-3:00 | **Checker catches a violation.** Claude Code stops, the hook output says decision 2 was violated with the quoted line, then Claude fixes it | "When Claude Code stops, a small local model checks each decision against the diff and sends a violation back once." |
| 3:00-3:25 | **Result in Jira.** Reload the panel: lozenges, evidence, "Advisory, reported by a developer's machine" | "The results land on the ticket for the reviewer, labeled advisory." |
| 3:25-3:55 | **Answer reused as a rule.** **As rule** on an answer, then the Intent rules page, Approve. Open a second ticket, Find gaps lists the rule. Optional 5 s: Rovo agent "What was decided for INT-n?" | "Lasting answers become rules a person approves, and they apply to every future ticket." |
| 3:55-4:20 | **Real numbers.** Slide with the val table (below). End card: repo + install link | "We measured it. On 40 labeled examples, a 4-billion-parameter local model catches half the violations at about five seconds a decision. That's why it's a tripwire, not a judge." |

## Numbers slide (validation split, n = 40, qwen3.5:4b unless noted)

| Checker mode | Accuracy | Violations caught | False flags | Unsure | Median s |
| --- | --- | --- | --- | --- | --- |
| line (default) | 0.53 | 50% | 19% | 3% | 5.4 |
| line_reason | 0.53 | 56% | 31% | 3% | 8.7 |
| agree | 0.48 | 44% | 13% | 20% | 14.9 |
| legacy | 0.45 | 31% | 6% | 62% | 10.1 |
| line, qwen3:8b | 0.48 | 25% | 13% | 3% | 10.7 |

Source: `~/intent/valcmp/eval/out/val-*.jsonl`, scored with `eval/score.py` metrics. If the experiment (ADDENDUM D.2) is run before recording, add its before/after numbers here and use them instead.

## Recording checklist

- [ ] Only the production Intent panel shows on issues
- [ ] MCP tools are switched on in admin, and `/mcp` is signed in
- [ ] Ollama running with `qwen3.5:4b`, already warm (run one check first)
- [ ] Tokens and web trigger URLs are never on screen (blur them if they are)
- [ ] Upload as Public on YouTube and paste the link into DEVPOST.md
