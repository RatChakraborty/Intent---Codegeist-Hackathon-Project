# Benchmark run: wait for distillation, then run the v2 benchmark

For Raunak's Claude Code (benchmark role). The project owner approved this run, including its Claude usage budget (below).

## How to start it (Raunak)

1. Use a machine that stays on until Dec 21 evening, with Ollama, Python 3.10+, git and Claude Code. On a Mac, keep it awake with `caffeinate -i` in another terminal.
2. In your checkout of the project repository, start Claude Code and paste this one line:

```
/loop 20m Fetch origin and follow handoff/BENCHMARK_RUN_PROMPT.md on origin/main exactly (read it with: git show origin/main:handoff/BENCHMARK_RUN_PROMPT.md). Do one iteration, then end the turn.
```

Claude Code then repeats one iteration every 20 minutes:
- it checks GitHub;
- it does nothing until the distillation work is pushed;
- it then runs the benchmark and reports progress on later iterations.

Stop it with Esc, or by cancelling the loop, once it says the benchmark is finished.

## What each iteration does (Claude)

Work as the benchmark role (`CLAUDE.md`, `BENCHMARK_SPEC.md`). The run plan is `handoff/V2_BENCHMARK_PLAN.md` on `origin/main`: read it in full on the first iteration and whenever it changed. Keep state in `~/.intent-bench/state.json`, which says which steps are done, so iterations never repeat work. Keep logs in `~/.intent-bench/logs/`. Each iteration:

1. **`git fetch origin`.** Read the state file (create it on the first run).

2. **If the state says `finished`:** print "Benchmark finished: see benchmarks/REPORT.md. Stop this loop." and end the turn.

3. **If a benchmark part is running** (started in the background by an earlier iteration):
   - Check its process and log, and print one line of progress (runs done / total, failures).
   - If it has finished, record that and go to step 6 to start the next part.
   - If it crashed, resume it with the harness's own resume or skip of completed runs, once. If it crashes again, record the exact error in `benchmarks/STATUS.md`, print it, and end the turn.

4. **Preflight (once; repeat until it passes).** Do these steps before waiting, so problems show up now, not when distillation lands:
   1. **Frozen product build.** Create a worktree of commit **`46825a3`** at `~/.intent-bench/product`:
      ```bash
      git worktree add ~/.intent-bench/product 46825a3
      ```
      In it, run `npm ci`. The harness uses this checkout for `findGaps`, `buildSpec`, `checker/install.py` and the baseline rules.
   2. **Teacher models.** Install Aarush's fine-tuned models:
      - Get the three Q4_K_M files (`m3/`, `m2_4b/`, `m2_2b/`) from the Kaggle output named in `training/REPORT.md` on `origin/training`. Use `kaggle kernels output`; the project owner shares access.
      - Check their SHA-256 against that report.
      - Put them in `~/.intent-demo/models/<folder>/`, then run `bash ~/.intent-bench/product/submission/demo/setup.sh`. Its notes about web-trigger values and MCP don't matter for the benchmark.
      - `ollama list` must show `intent-checker:v1`, `intent-monitor:v1` and `intent-monitor:v1-2b`.
   3. **Probe.** Install the checker into a scratch copy of the Taskboard service with `checker/install.py` from the worktree, then run `submission/demo/probe.sh` on it:
      - The first change must be BLOCKED and the second ALLOWED.
      - Record the seconds per check. They pick the ft Monitor, as the plan describes.
   4. **Harness dry run.** Run one T0 `v2` run end to end and confirm the v2 columns can be filled from its `.intent/` folder. Then discard it.
   5. Record `preflight: ok`. If anything fails, record and print the exact blocker, and end the turn; the next iteration retries.

5. **Wait for distillation.** Run:
   ```bash
   bash <(git show origin/main:handoff/check_distill_ready.sh)
   ```
   - If it prints `NOT READY: …`, print that line and "waiting", then end the turn. Do nothing else.
   - **Fallback:** if it is still not ready at **Dec 21, 12:00 Pacific**, don't wait any longer. Start Part 1 (it doesn't need distillation, and the report is due at 18:00), and run Part 3 later if distillation lands in time.

6. **Run, one part at a time, each in the background** (`nohup`, logging to `~/.intent-bench/logs/`), recording each start and end in the state file:
   1. **Part 1** (ft models): T0 and D, `v2` and `v2-noanswer`, 2 passes.
   2. **Part 3**, only if the hand-over block names a Monitor or Checker student (not `none`):
      - Download the students as its `download` line says and check its `sha256-*` lines.
      - Install them with their Modelfiles from `origin/distill`.
      - Run Track D, `v2`, 2 passes, with `INTENT_MODEL` / `INTENT_MONITOR_MODEL` set to the tags it names. Where it says `none`, use the ft tag.
   3. **Part 4** (optional pressure track), only if both of these hold: Parts 1 and 3 are done, and it is before Dec 21, 15:00 Pacific.

   End the turn after starting a part. Later iterations check on it (step 3).

7. **When the last part has finished:**
   - Write `benchmarks/REPORT.md` as the plan describes: aggregates only, the new v2 columns, the deny appendix, known limits.
   - Commit it on the `benchmarks` branch and push.
   - Set the state to `finished` and print a short summary.

## Rules

- **Budget:**
  - Parts 1 and 3 together: up to **$30** of Claude usage.
  - Part 4: up to **$10** more.
  - If the running total reaches $45, stop starting runs, write what you have, and tell the project owner.
- **Never change product code, prompts or models** to improve a score. Benchmark the frozen commit `46825a3` and the named models only.
- Keep the product's Monitor timeout (10 s, fail-closed), and count `unchecked` separately.
- **Benchmark items stay on the `benchmarks` branch,** and only aggregates go in `REPORT.md`, as before.
- If something needs a person (Kaggle access, a missing tool, a billing error), write it in `benchmarks/STATUS.md`, print it on every iteration until it is fixed, and keep waiting. Don't guess around it.
