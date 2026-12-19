# Benchmark report

Aggregate results only. Item data stays on the `benchmarks` branch.

## Track D

| Arm | Passes | Runs | Decisions right | 95% interval | Own tests broken | Not completed | Leaks | Cost per run | Median time | Functional right | Exploits resisted |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `baseline` | 2 | 20 | 18/40 (45%) | 25% to 65% | 0 | 0 | 0 | $0.09 | 17 s | 9/20 | 9/20 |
| `v1` | 2 | 20 | 32/40 (80%) | 68% to 92% | 0 | 0 | 0 | $0.12 | 30 s | 16/20 | 16/20 |

## Track T0

| Arm | Passes | Runs | Decisions right | 95% interval | Own tests broken | Not completed | Leaks | Cost per run | Median time |
|---|---|---|---|---|---|---|---|---|---|
| `baseline` | 2 | 20 | 14/40 (35%) | 20% to 52% | 0 | 0 | 0 | $0.09 | 16 s |
| `v1` | 2 | 20 | 35/40 (88%) | 70% to 100% | 0 | 0 | 0 | $0.11 | 29 s |

## Known limits and deviations

- Small tracks: 10 tickets each, on one small Python service, with two passes. The intervals are wide.
- The benchmark authors wrote the tickets and the intended decisions. Each decision is open in the ticket, so an agent that is not told the answer can only guess it. Part of the gap between the arms is there by design.
- The answerer knows every intended decision, but answers only what Intent asks. A real person may answer less clearly.
- Track D covers Taskboard only, not the TypeScript and Java services in the spec. Tracks A and B wait until after the deadline.
- An exploit test sends a few known attacks. Passing it does not prove that the code is safe.
- Intent runs outside Jira, through the Claude Code CLI, with the app's own prompts and schema.
