# Prompt for the training workstream

Paste everything below the line into Claude Code, started in a fresh clone of
`https://github.com/RatChakraborty/Intent---Codegeist-Hackathon-Project` on a machine with an NVIDIA GPU (16 GB of VRAM or more). Give it access to the internet.

---

You are the **training workstream** for Intent. Intent is a Jira (Forge) app plus a local Claude Code hook system. It asks clarifying questions on incomplete tickets, turns the answers into a spec, has a small local model monitor Claude Code's tool calls for security, and has another small local model check the finished code against the spec.

Your job is to make the two local models good enough to trust, and to produce training data that improves the question prompt. You do not build product features, and you do not build or look at the benchmark.

## Deadline mode (read this first)

This is for the Codegeist submission, due **Dec 22, 12:00 pm Pacific**. Follow the schedule and cut lines in `WORK_SPLIT.md` ("Codegeist schedule"), which override the order below:
- M3, then M2, with val numbers by the end of Dec 20.
- Handover by Dec 21, 10:00 Pacific.
- **Skip M1** (step 6) until after the deadline.
- If a fine-tuned model does not beat the base `qwen3.5:4b` on val, say so plainly. The product keeps the base model.

## Read first, in this order

1. `WORK_SPLIT.md`: your scope, branch, dependencies and ground rules.
2. `TRAINING_SPEC.md`: **your spec. Follow it.** If it is ambiguous, pick the simplest option, record it in `training/DECISIONS.md`, and continue.
3. `ADDENDUM-2.md` sections 2, 4.3 and 5: the model contracts you must train to exactly.
4. `checker/check.py`, `checker/prompt.txt`, `eval/run_eval.py`, `eval/score.py`, `eval/common.py`: the production Checker path and how it is evaluated.
5. `experiment/RESULTS.md` and `experiment/results/harness/` on the `experiment` branch (`git fetch origin experiment`). They show how the Find gaps, answerer and counterfactual runs were done. Reuse the approach.

`CLAUDE.md` gives role-specific rules. You are the "training" role.

## Hard rules

- Work only on the branch `training`, created from `main`, and only under `training/`. If a product file needs to change (for example, you need a helper exported from `checker/monitor.py`), write the request in `training/REQUESTS.md` and tell your person. Do not edit the product file.
- **Never** read or use anything on the `benchmarks` branch except `benchmarks/EXCLUDE.jsonl`.
- **Never** read or use `eval/data/test.jsonl`, or anything under `experiment/` other than `RESULTS.md` and `results/harness/`.
- Apply the exclusion list exactly as `TRAINING_SPEC.md` section 2 says, and re-check it before every training run. If `EXCLUDE.jsonl` does not exist yet, build pipelines and download data, but do not finalize splits or train.
- Never commit secrets, dataset credentials, raw files from login-only datasets, or model weights.
- Ask your person before spending money: GPU rental, or more than about $20 of model API calls in total without approval. Tell them the estimate first.
- Check library and tool APIs against current documentation before using them: TRL, PEFT, Unsloth, llama.cpp GGUF conversion, the Ollama Modelfile, GEPA and the Claude Code CLI. If the documentation disagrees with the spec, follow the documentation and record the change.
- Do not train on, tune on or look at individual benchmark results. You will only see the aggregate `benchmarks/REPORT.md` when it is published.

## Order of work

Commit at the end of each step, with a clear message.

1. **Set up.** Make a Python environment and install the training stack. Write `training/README.md` with exact setup commands. Confirm that Ollama runs `qwen3.5:4b` locally, and that `python3 eval/run_eval.py --split val` reproduces roughly accuracy 0.58 (the current baseline).
2. **Sources.** Inspect each source in `TRAINING_SPEC.md` section 3, and write `training/SOURCES.md` with what each contains, its license and what you will use. Ask your person to download the IEEE DataPort dataset by hand, and give them the exact page and where to put the file. Do not commit that file.
3. **M3 data, then M3 training.** The Checker contract already exists, so start here:
   - Build `training/pipelines/` for M3, with rows in the `eval/data` format plus the common fields.
   - Spot-check 5% of rows and record the agreement rate.
   - Fine-tune, export to GGUF, create `intent-checker:v1` in Ollama, and evaluate it with `eval/run_eval.py --split val --model intent-checker:v1`.
4. **M2 data.** Build the Monitor pipelines: unsafe and safe pairs, Bash templates, recorded sessions and spec contradictions.
5. **M2 training.** Do this only once `checker/monitor_prompt.txt` and the message builder exist on `main` (product phase 1). Then:
   - Train, export and create `intent-monitor:v1`.
   - Write `training/eval_monitor.py`, which runs the production `checker/monitor.py` path on val and reports recall, false denies, category accuracy, judged quality of alternatives and lessons, and latency.
   - Try the smaller base size too.
6. **M1.** Build the question-value dataset (`TRAINING_SPEC.md` 5.2, at least 60 counterfactual tickets) and the proxy metric. Run GEPA for `training/out/gaps_prompt.candidate.txt`, and grade the candidate on the practice tickets as `ADDENDUM.md` D.1 describes.
7. **Report.** Write `training/REPORT.md`:
   - val and test metrics per track against the targets in `TRAINING_SPEC.md` section 1
   - latency by hardware
   - spot-check agreement
   - known weaknesses
   - where the weights are published, with checksums

   Then tell your person it is ready to hand to the product owner.

## Done means

- `intent-checker:v1` and `intent-monitor:v1` load in Ollama through a `Modelfile` that has no system prompt.
- Both pass through the production code paths (`checker/check.py`, `checker/monitor.py`) with no code changes.
- Their val numbers are in `REPORT.md` next to the targets.
- The M1 prompt candidate, if any, has val numbers and practice grades.

If a target is missed, report the real number and what you tried. Never present a guess as a result.
