# Working rules for Intent

`SPEC.md` is the source of truth, with `ADDENDUM.md` winning where they conflict.

1. Work through the phases in SPEC.md section 12 in order. Commit at the end of each phase.
2. Do not stop to ask questions the spec answers. For small gaps pick the simplest option, record it in `DECISIONS.md`, and continue.
3. Stop only for a step marked HUMAN, a billing or permission error, or a platform behavior that makes a requirement impossible. Put the exact blocker in `STATUS.md`, then continue with work that does not depend on it.
4. Do not write tests. Do not create or edit anything under `tests/` or `eval/data/`, and do not read `TEST_SPEC.md` or `eval/data/`. Run supplied tests; fix the code, not the tests. If a test contradicts the spec, describe it in `QUESTIONS.md` and leave the test alone.
5. Check Forge, Claude Code and Ollama API details against current documentation. If the documentation disagrees with the spec, follow the documentation, keep the contracts in SPEC.md section 4 where possible, and record the change in `DECISIONS.md`.
6. No mock data and no placeholder behavior in app code. A feature is done when it works on a real ticket.
7. Never commit secrets. `.env` and `.intent/` stay in `.gitignore`.
8. Keep `STATUS.md` current with what works, what is untested and what is blocked.
