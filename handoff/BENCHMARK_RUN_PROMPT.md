# Benchmark run: wait for distillation, then run the v2 benchmark

For the distillation and dashboard owner's Claude Code. The project owner assigned this run to you, and approved it including its Claude usage budget (below). Raunak wrote the benchmark harness, so ask him if it does something unexpected.

## How to start it (person)

1. Use a machine that stays on until Dec 21 evening, with Ollama, Python 3.10+, Node.js, git and Claude Code. On a Mac, keep it awake with `caffeinate -i` in another terminal.
2. Open a **separate** Claude Code session for this. Don't use the session doing the distillation (see "Role" below). In your checkout of the project repository, paste this one line:

```
/loop 20m Run: git fetch origin && git show origin/main:handoff/BENCHMARK_RUN_PROMPT.md. Then follow that file's "Each iteration" section exactly for one iteration, and end the turn.
```

Every 20 minutes Claude does one iteration:
- the first iterations prepare everything;
- then it waits, doing nothing, until the distillation hand-over is pushed;
- then it runs the benchmark, and later iterations report progress.

Stop the loop (Esc, or cancel it) once it says the benchmark is finished.

## Role (Claude)

- **While waiting:** you are still in the distillation and dashboard role, so its read limits in `CLAUDE.md` apply. Prepare everything except the benchmark items.
- **Once the hand-over check says READY (or the fallback time passes):** you switch to the **benchmark runner** role, by the project owner's decision:
  - You may read and run `benchmarks/` on the `benchmarks` branch (harness and items), as `BENCHMARK_SPEC.md` describes. Push only to the `benchmarks` branch.
  - **From that moment, no more training, distillation or changes to any model or training data, in any session.** The benchmark items must not reach the models. If a student model needs another round after this, that's after Codegeist, and it must be benchmarked on new items.
  - Never copy benchmark items into `distill/`, `dashboard/` or anywhere else. Only aggregates go in `benchmarks/REPORT.md`.

## Each iteration (Claude)

The run plan is `handoff/V2_BENCHMARK_PLAN.md` on `origin/main`. Read it in full on the first iteration and whenever it has changed. Keep state in `~/.intent-bench/state.json` (which steps are done), so iterations never repeat work. Keep logs in `~/.intent-bench/logs/`.

1. **`git fetch origin`.** Read the state file, creating it on the first iteration.

2. **If the state is `finished`:** print "Benchmark finished: see benchmarks/REPORT.md. Stop this loop." and end the turn.

3. **If a part is running** (started in the background by an earlier iteration):
   - Check its process and log, and print one line of progress (runs done / total, failures).
   - If it has finished, record that and go to step 6 to start the next part.
   - If it crashed, resume it once with the harness's resume or skip of completed runs. If it crashes again, record the exact error in `benchmarks/STATUS.md` (on the `benchmarks` branch), print it, and end the turn.

4. **Preflight (once; repeat until it passes).** Don't read anything under `benchmarks/` except `REPORT.md` yet.
   1. **Frozen product build.** Create a worktree of commit **`46825a3`** at `~/.intent-bench/product`, then run `npm ci` in it:
      ```bash
      git worktree add ~/.intent-bench/product 46825a3
      ```
   2. **Teacher models.** Install Aarush's fine-tuned models:
      - Get the three Q4_K_M files (`m3/`, `m2_4b/`, `m2_2b/`) from the Kaggle output named in `training/REPORT.md` on `origin/training`.
      - Check their SHA-256 against that report.
      - Put them in `~/.intent-demo/models/<folder>/`, then run `bash ~/.intent-bench/product/submission/demo/setup.sh`. Its notes about web-trigger values and MCP don't matter here.
      - `ollama list` must show `intent-checker:v1`, `intent-monitor:v1` and `intent-monitor:v1-2b`.
   3. **Probe.**
      - Make a scratch repo from the Taskboard service:
        ```bash
        git -C ~/.intent-bench/product archive origin/experiment experiment/service | tar -x -C <dir> --strip-components=2
        ```
        Then `git init` it and commit.
      - Install the checker with `~/.intent-bench/product/checker/install.py <dir>`, and run `bash ~/.intent-bench/product/submission/demo/probe.sh <dir>`.
      - The first change must be BLOCKED and the second ALLOWED. Record the seconds per check: they choose the Monitor of the ft set (see the plan).
   4. Record `preflight: ok`. If anything fails, record and print the exact blocker and end the turn; the next iteration retries.

5. **Hand-over check.** Run this exactly:
   ```bash
   if git fetch -q origin distill 2>/dev/null && R="$(git show origin/distill:distill/REPORT.md 2>/dev/null)"; then
   printf '%s' "$R" | python3 -c '
   import re, sys
   m = re.search(r"<!--\s*benchmark-handoff\s*\n(.*?)-->", sys.stdin.read(), re.S)
   f = dict(re.findall(r"^\s*([a-z0-9-]+)\s*:\s*(.+?)\s*$", m.group(1), re.M)) if m else {}
   ok = f.get("status") == "ready" and all(f.get(k) for k in ("monitor", "checker", "download"))
   print("READY" if ok else "NOT READY: status is " + f.get("status", "missing (no hand-over block yet)"))
   [print(k + ": " + f[k]) for k in ("monitor", "checker", "download", "sha256-monitor", "sha256-checker") if ok and f.get(k)]'
   else echo "NOT READY: no distill branch or no distill/REPORT.md yet"; fi
   ```
   - **NOT READY** and before **Dec 21, 12:00 Pacific:** print the line and "waiting", then end the turn. Do nothing else.
   - **NOT READY at or after Dec 21, 12:00 Pacific:**
     - Before switching roles: make sure the distillation session has stopped training. Ask the person if you can't tell, and wait for the answer.
     - Then switch to the runner role and start Part 1 anyway. The report is due at 18:00.
     - Run Part 3 later if the hand-over lands in time.
   - **READY:** save the printed lines to the state file, switch to the runner role (see "Role"), and continue.

6. **First runner iteration only.**
   - Read `BENCHMARK_SPEC.md` and the harness on `origin/benchmarks`.
   - Do one T0 `v2` dry run end to end, and confirm the plan's v2 columns can be filled from its `.intent/` folder. Then discard it.

7. **Run one part at a time, each in the background** (`nohup`, logging to `~/.intent-bench/logs/`). Record each start and end in the state file, and end the turn after starting a part.
   1. **Part 1** (ft models): T0 and D, `v2` and `v2-noanswer`, 2 passes.
   2. **Part 3**, only if the hand-over names a Monitor or Checker student (not `none`):
      - Download the students as its `download` line says, and check the `sha256-*` lines.
      - Create their tags with the Modelfiles in `distill/export/` on `origin/distill`.
      - Run Track D, `v2`, 2 passes, with `INTENT_MODEL` / `INTENT_MONITOR_MODEL` set to the student tags. Where the hand-over says `none`, use the ft tag.
   3. **Part 4** (optional pressure track), only if both hold: Parts 1 and 3 are done, and it is before Dec 21, 15:00 Pacific.

**Progress on GitHub (runner role only):** the project owner watches the run from GitHub. Keep a section at the top of `benchmarks/STATUS.md` on the `benchmarks` branch titled `## v2 run (live)`, and update it, then commit and push:
- when a part starts or finishes;
- at most once an hour while a part runs;
- whenever something blocks the run.

Use the same line as the commit message, starting with `v2 run:`, because the product side follows the run from the commit log. Each update is one line, for example: `2026-12-21 03:10 UTC · Part 1 running · 34/80 runs done · 0 failed · ~$9 used · ft Monitor intent-monitor:v1`. Counts only: no item names, ticket text or code.

8. **When the last part has finished:**
   - Write `benchmarks/REPORT.md` as the plan says: aggregates only, the new v2 columns, the deny appendix, known limits.
   - Commit and push it on the `benchmarks` branch.
   - Set the state to `finished` and print a short summary.

## Rules

- **Budget:**
  - Parts 1 and 3 together: up to **$30** of Claude usage.
  - Part 4: up to **$10** more.
  - At a running total of $45: stop starting runs, write up what you have, and tell the project owner.
- **Never change product code, prompts or models to improve a score.** Benchmark the frozen commit `46825a3` and the named models only.
- Keep the product's Monitor timeout (10 s, fail-closed), and count `unchecked` separately.
- **When something needs a person** (Kaggle access, a missing tool, a billing error):
  - write it in `~/.intent-bench/state.json` and print it on every iteration until it's fixed;
  - keep waiting, and don't guess around it.
