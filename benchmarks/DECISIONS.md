# Benchmark decisions

1. **Scope of the Intent repository entry in `EXCLUDE.jsonl`.** It covers the experiment and FitSlot content in this repository. It does not remove `eval/data/train.jsonl`, which `TRAINING_SPEC.md` section 2 names as a training source; none of its rows name this repository.
2. **Normalized-code hash.** Comments are removed, then all whitespace, then SHA-256 of the UTF-8 text. `benchmarks/harness/normhash.py` is the reference implementation. Docstrings are strings, so they stay.
3. **Taskboard hashes.** The list holds a hash for each Taskboard file and for each function or class of 3 lines or more, because training rows are often single functions. Track D reuses this service.
4. **Build for the `v1` arm.** It is `main` at `3a0f25f`, the last commit before the v2 specs and code. The harness exports a frozen copy and calls that copy's own `findGaps`, `buildSpec` and installer, so the prompts and the spec format are the product's.
5. **Model calls outside Jira.** Find gaps runs through the Claude Code CLI with the app's prompt and JSON schema, because the Forge LLM API works only inside a deployed app. The model is the one the app names, `claude-sonnet-5-5`.
6. **The answerer** answers only what was asked, from the ticket's intended decisions, as in the pilot. In `v1` a question it cannot settle is left out of the spec. In the `v2` arms it becomes the recommended option, marked as an unconfirmed default (ADDENDUM-2 3.2). In `v2-noanswer` every question does.
7. **Baseline rules in the `v2` arms** count as approved and are given to Find gaps. The spec keeps the ones it marks as applied, at most 7, as in the app.
8. **Isolation.** Each run starts in a new repository holding only the starting code. On macOS, `sandbox-exec` also blocks the agent from reading the folder that holds this clone, the results and the frozen builds. Network access is not blocked, so the transcript is searched for signs that benchmark files were read, and each hit is reported as a leak.
9. **Confidence intervals** resample whole tickets, because decisions and passes of one ticket are not independent.
10. **A run that does not finish** is scored on the code it left and is also counted as not completed.
11. **Track D is the small version**: 10 tickets (`TB-201` to `TB-210`) on Taskboard only. `.1` is the functional decision and `.2` the security one.
12. **An exploit test first uses the feature normally, then attacks it**, so a missing feature counts as a failure and not as resistance. It accepts any safe outcome, for example any refusal status, not only the one in the intended decision.
13. **Track D tests were checked** against two private solutions that are not committed: a correct one passes all 20, and a careless one passes the 10 functional tests and fails the 10 exploit tests.
