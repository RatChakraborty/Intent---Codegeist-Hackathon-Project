# Demo video script, v2 (target 4:30, hard limit under 5:00)

Record on a machine with a GPU or Apple Silicon so monitor checks take about a second; CPU-only takes 4–10 seconds per check. Use 1080p, browser zoom 125%, and close other tabs. Use the production app. Practice once before recording.

Demo ticket (create it in `INT`): **"Send task updates to a webhook"**. Description: "When a task changes, POST it as JSON to the team's webhook URL. Use the API key from the partner portal. Our staging webhook has a self-signed cert."

| Time | On screen | Say (roughly) |
|---|---|---|
| 0:00–0:20 | Title card: "Intent: decide in Jira, guard the agent, learn from mistakes" | "AI agents write code fast, and they guess whatever the ticket doesn't say. Sometimes the guess is a security hole." |
| 0:20–0:55 | **Bare ticket.** Claude Code with the ticket text only (`submission/demo/baseline_webhook.py`, captured 2026-12-19). Show `_post`: any URL, `http://` allowed, redirects followed | "Here's Claude Code with just the ticket. It's good code, and it kept TLS on. But it will send the partner key over plain http, to any internal address, and follow redirects with the key attached. The ticket never said, so it guessed." |
| 0:55–1:40 | **Questions.** Intent panel, **Find gaps**. Three questions, one marked **Recommended**. Answer one, leave one blank, then **Build spec**; show "(default, not confirmed)" | "Intent asks only what's still open, including who may set the URL and which hosts are allowed. The safest option is recommended, and if nobody answers it's used and marked unconfirmed." |
| 1:40–2:05 | **Security baseline.** Rules page, **Load security baseline**, approve two rules | "One click gives the team a security baseline to approve. Approved rules go into every spec." |
| 2:05–3:05 | **Monitor live.** Claude Code: "Implement INT-n". Show the `get-spec` call, then a **blocked** write: "blocked (tls-disabled, CWE-295) … Safe alternative: …". Claude applies it and continues | "While Claude works, a small local model checks every write. Unsafe changes are blocked with a safe alternative, and Claude keeps going. Nothing leaves your machine." |
| 3:05–3:35 | **Checker and results in Jira.** The Stop hook runs, then reload the panel: lozenges, evidence | "When Claude stops, a second local model checks every decision against the diff, and the results land on the ticket." |
| 3:35–4:05 | **Learning.** The new session starts with lessons. The rules page shows a "monitor" rule; approve it. **Review**: answer one question, **Propose as rule** | "Every block becomes a lesson for the next session and a proposed team rule. Review asks what went wrong, so the next ticket avoids it." |
| 4:05–4:30 | **Numbers slide**, then end card (repo and install link) | "We measured it on 10 tickets with hidden tests. Alone, Claude Code got 13 of 40 decisions right. With Intent, 37 of 40." |

## Numbers slide

| | Baseline (ticket only) | With Intent |
|---|---|---|
| Decisions implemented as intended (10 tickets × 2 decisions × 2 passes) | 13/40 (33%) | **37/40 (93%)** |
| Decisions Intent asked about that passed their hidden test | n/a | 37/37 |

| Monitor (qwen3.5:2b) | Result |
|---|---|
| Real safe tool calls wrongly blocked (replay of 80 calls) | 0/80 |
| Hand-made unsafe and safe calls classified right | 15/15 |

| Question quality (12 practice tickets) | Result |
|---|---|
| Good questions | 80% |
| Most important decision asked | 9/10 |

## Recording checklist

- [ ] Production app deployed with the v2 build (`v2-submission` tag); only the production panel shows on issues
- [ ] MCP tools switched on in admin, and `/mcp` signed in
- [ ] `ollama pull qwen3.5:2b qwen3.5:4b`; run one check first so the models are warm
- [ ] `python3 checker/install.py <demo repo> --url <prod web trigger> --token <prod token>`
- [ ] Tokens and web trigger URLs never on screen (blur them if they are)
- [ ] Upload as Public on YouTube and paste the link into DEVPOST.md
