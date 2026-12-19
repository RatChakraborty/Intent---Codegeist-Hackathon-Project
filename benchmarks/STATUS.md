# Benchmark status

Following the Codegeist schedule in `WORK_SPLIT.md`. Tracks A and B wait until after the deadline.

| Step | State |
|---|---|
| `EXCLUDE.jsonl` | First version published: TB and FitSlot tickets, their repository, Taskboard code hashes. Grows with tracks C and D. |
| Harness | Built. The scorer gives the same result as the pilot on all 50 saved pilot results. All four arms ran end to end on one ticket with a fake Claude, so no real agent run has been made yet. |
| T0 (`baseline`, `v1`, two passes) | Waiting for approval of the cost and for free disk space (the harness needs 4 GB) |
| Track D, small (8 to 10 Taskboard tickets) | Not started |
| Track C, small (about 100 items) | Not started |
| Unit tests for the Monitor and lessons (branch `tests`) | Written. 9 cases fail on `main` at f189ada, from 3 product findings: see `QUESTIONS.md` here. |
| `v2` runs and `REPORT.md` | Waiting for the `v2-submission` tag |
