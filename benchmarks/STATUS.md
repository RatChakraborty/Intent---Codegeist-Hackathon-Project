# Benchmark status

Following the Codegeist schedule in `WORK_SPLIT.md`. Tracks A and B wait until after the deadline.

| Step | State |
|---|---|
| `EXCLUDE.jsonl` | First version published: TB and FitSlot tickets, their repository, Taskboard code hashes. Track D tickets added. Grows with track C. |
| Harness | Built. The scorer gives the same result as the pilot on all 50 saved pilot results. The two `v2` arms have only run with a fake Claude. |
| T0 (`baseline`, `v1`, two passes) | Done: 40 runs, $3.86. `baseline` 14 of 40 decisions right, `v1` 35 of 40. |
| Track D, small (10 Taskboard tickets) | Done: 40 runs, $4.12. `baseline` 18 of 40 decisions right, `v1` 32 of 40. Every failure was read and is a real one. In `v1`, each was a decision that Find gaps did not ask about. |
| Track C, small (about 100 items) | Waiting for the dataset link and download |
| Unit tests for the Monitor and lessons (branch `tests`) | Written. 9 cases fail on `main` at f189ada, from 3 product findings: see `QUESTIONS.md` here. |
| `v2` runs and `REPORT.md` | Waiting for the `v2-submission` tag |

## v2 run (live)

Part 4 running (baseline and v2-monitor-off pass 1 done) · 13/36 runs done · 0 not completed · ~$2.34 used
