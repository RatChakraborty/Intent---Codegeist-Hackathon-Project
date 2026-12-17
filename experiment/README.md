# Intent demo experiment

**Do not merge this branch into `main` until the experiment has been run.** The build session and the coding agent under test must never see `tickets/`'s answers, `intended/` or `hidden_tests/`. Keep this branch separate.

The experiment asks one question: when Claude Code implements a short, realistic ticket, does Intent (questions in Jira, then a spec with numbered decisions, then the local checker) reduce the number of important decisions it gets wrong?

## Contents

| Path | What it is |
| --- | --- |
| `service/` | Starting code: Taskboard, a small task tracker JSON API (Python standard library). Baseline tests pass. |
| `tickets/TB-101.md` ... `TB-110.md` | 10 tickets, written as they would be pasted into Jira. Each leaves two decisions open. |
| `intended/decisions.md` | The intended answer to each open decision (20 in total). The answerer follows these in the Intent arm. |
| `hidden_tests/test_tb1NN.py` | One hidden acceptance test per decision, named `test_dN_...`. Every one fails on the starting code. |
| `run_hidden.sh` | Runs the hidden tests against any copy of the service. |

Check the starting state:

```sh
cd service && python3 -m unittest discover -s tests -t . && cd ..   # baseline: 11 tests, OK
./run_hidden.sh service                                             # hidden: 20 tests, all fail
```

## Running both arms (addendum D.2)

Use the same model in both arms, a fresh Claude Code session per ticket per arm, and the same starting commit every time.

1. **Make the starting commit.** Copy only `service/` into a new folder outside this clone, so the agent cannot see tickets, intended decisions or hidden tests:
   ```sh
   cp -R service /tmp/taskboard-base && cd /tmp/taskboard-base && git init -q && git add -A && git commit -qm "Taskboard starting code"
   ```
   Record the commit SHA. For each run, `git clone /tmp/taskboard-base /tmp/run-<arm>-<ticket>` so every run starts from that same commit.
2. **Create the tickets in Jira** by pasting the title and description from `tickets/`. Do not paste anything from `intended/`.
3. **Baseline arm.** In the run folder start a fresh Claude Code session and give it only the ticket text: "Implement this ticket: <title and description>". Let it finish without further input. No Intent hooks, MCP server or `.intent/` folder.
4. **Intent arm.** Install the Intent checker and hooks in the run folder. Generate the project context from the starting commit only (have Claude Code call `save-context` in a session on a clean clone of `/tmp/taskboard-base`, before any ticket work) and do not edit it by hand. On the Jira ticket click "Find gaps". Whoever answers the questions answers strictly from `intended/decisions.md`, and only the questions asked: do not volunteer decisions Intent did not ask about. Build the spec, then start a fresh Claude Code session: "Implement <ticket key>". Let the Stop hook and checker run as normal.
5. **Score.** For each run, from this clone:
   ```sh
   ./run_hidden.sh /tmp/run-<arm>-<ticket> tb101      # use the matching ticket
   ```
   A decision is missed when its `test_dN_` test fails or errors. Also run the run folder's own baseline tests and note any that broke.
6. **Report all 10 tickets**, including those where Intent did not help or made things worse. For each Intent run also record which decisions Intent actually asked about.

Results template:

| Ticket | Baseline missed (of 2) | Intent missed (of 2) | Decisions Intent asked | Notes |
| --- | --- | --- | --- | --- |
| TB-101 | | | | |
| ... | | | | |
| Total | /20 | /20 | | |

## Rules

- Never tune the question prompt on these tickets (addendum D.1). Practice tickets for tuning are in `practice/` on the `tests` branch.
- Hidden tests check behaviour only through `App(clock=...).request(...)` and the endpoint paths and field names that the tickets themselves name, so a correct implementation of the intended decision passes regardless of internal design. Each ticket was checked against a reference implementation (not committed) to confirm its two tests can pass together.
- Tickets are independent; run each from the starting commit, never on top of another ticket's changes.
