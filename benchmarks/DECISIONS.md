# Benchmark decisions

1. **Scope of the Intent repository entry in `EXCLUDE.jsonl`.** It covers the experiment and FitSlot content in this repository. It does not remove `eval/data/train.jsonl`, which `TRAINING_SPEC.md` section 2 names as a training source; none of its rows name this repository.
2. **Normalized-code hash.** Comments are removed, then all whitespace, then SHA-256 of the UTF-8 text. `benchmarks/harness/normhash.py` is the reference implementation. Docstrings are strings, so they stay.
3. **Taskboard hashes.** The list holds a hash for each Taskboard file and for each function or class of 3 lines or more, because training rows are often single functions. Track D reuses this service.
