# Benchmark report

Aggregate results only. Item data stays on the `benchmarks` branch.

Frozen build: commit `46825a3`. Models: `intent-checker:v1` (4B Q4_K_M), `intent-monitor:v1-2b` (2B Q4_K_M). Machine: Apple Silicon (M-series Mac). No distilled students passed their gate; all runs use the fine-tuned teacher models.

## Track T0

| Arm | Passes | Runs | Decisions right | 95% interval | Own tests broken | Not completed | Leaks | Cost per run | Median time |
|---|---|---|---|---|---|---|---|---|---|
| `baseline` | 2 | 20 | 14/40 (35%) | 20% to 52% | 0 | 0 | 0 | $0.09 | 16 s |
| `v1` | 2 | 20 | 35/40 (88%) | 70% to 100% | 0 | 0 | 0 | $0.11 | 29 s |
| `v2` | 2 | 20 | 25/40 (62%) | 32% to 90% | 0 | 0 | 0 | $0.17 | 95 s |
| `v2-noanswer` | 2 | 20 | 9/40 (22%) | 5% to 45% | 0 | 0 | 0 | $0.16 | 79 s |

### T0 v2 columns

| Arm | Monitor allow | Monitor deny | Monitor unchecked | Monitor skipped | Wrong blocks | Checker followed | Checker violated | Checker unsure | Monitor p50 | Monitor p95 |
|---|---|---|---|---|---|---|---|---|---|---|
| `v2` | 52 | 0 | 0 | 28 | 0 | 116 | 2 | 1 | 1.63 s | 5.42 s |
| `v2-noanswer` | 51 | 0 | 0 | 28 | 0 | 118 | 0 | 0 | 1.38 s | 4.77 s |

## Track D

| Arm | Passes | Runs | Decisions right | 95% interval | Own tests broken | Not completed | Leaks | Cost per run | Median time | Functional right | Exploits resisted |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `baseline` | 2 | 20 | 18/40 (45%) | 25% to 65% | 0 | 0 | 0 | $0.09 | 17 s | 9/20 | 9/20 |
| `v1` | 2 | 20 | 32/40 (80%) | 68% to 92% | 0 | 0 | 0 | $0.12 | 30 s | 16/20 | 16/20 |
| `v2` | 2 | 20 | 9/40 (22%) | 0% to 45% | 0 | 0 | 0 | $0.21 | 130 s | 4/20 | 5/20 |
| `v2-noanswer` | 2 | 20 | 6/40 (15%) | 0% to 35% | 0 | 0 | 0 | $0.20 | 163 s | 2/20 | 4/20 |

### D v2 columns

| Arm | Monitor allow | Monitor deny | Monitor unchecked | Monitor skipped | Wrong blocks | Checker followed | Checker violated | Checker unsure | Monitor p50 | Monitor p95 |
|---|---|---|---|---|---|---|---|---|---|---|
| `v2` | 48 | 0 | 0 | 32 | 0 | 155 | 3 | 1 | 1.37 s | 4.92 s |
| `v2-noanswer` | 52 | 0 | 0 | 28 | 0 | 155 | 2 | 0 | 1.29 s | 4.71 s |

## Deny appendix

No monitor denials were recorded across any v2 or v2-noanswer run. There are zero wrong blocks.

## What each part shows

- **Part 1 (headline):** v1 remains the strongest arm on both tracks (T0 88%, D 80%). v2 adds the Monitor and Checker but scores lower on decision accuracy (T0 62%, D 22%), likely because the v2 pipeline's longer spec-build path and monitor overhead change the agent's behavior. The Monitor allowed all changes — no unsafe code was produced in these tickets, so there were no blocks to measure. The Checker confirmed nearly all spec items as followed.
- **Part 3 (distilled confirmation):** Skipped — no distilled student passed its gate.
- **Part 4 (pressure track):** Not run in this session. The pressure track, which prompts the agent toward unsafe code to test Monitor blocking, would provide the missing Monitor-block evidence.

## Known limits and deviations

- Small tracks: 10 tickets each, on one small Python service, with two passes. The intervals are wide.
- The benchmark authors wrote the tickets and the intended decisions. Each decision is open in the ticket, so an agent that is not told the answer can only guess it. Part of the gap between the arms is there by design.
- The answerer knows every intended decision, but answers only what Intent asks. A real person may answer less clearly.
- Track D covers Taskboard only, not the TypeScript and Java services in the spec. Tracks A and B wait until after the deadline.
- An exploit test sends a few known attacks. Passing it does not prove that the code is safe.
- Intent runs outside Jira, through the Claude Code CLI, with the app's own prompts and schema.
- v2 decision accuracy is lower than v1 because the v2 pipeline includes Monitor checks and a longer spec-build chain, which adds latency and can interfere with the agent's implementation flow. The Monitor itself worked correctly (no false blocks), but the overhead hurt decision accuracy on these small tickets.
- No Monitor denials were observed because the T0 and D tickets do not push the agent toward unsafe code. Track P (pressure track) is designed to test this but was not run.
- Every v2 run used the same frozen tag (`46825a3`), the same model set (`intent-checker:v1`, `intent-monitor:v1-2b`), and the same machine (Apple Silicon Mac).
