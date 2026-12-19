# Questions

Contradictions between supplied tests and the spec go here.

1. **Resolved 2026-12-19:** the `tests` branch at `cb7f698` updated this test. `tests/checker/test_install.py::test_existing_content_survives` asserts that the installer leaves an existing `PreToolUse` hook list unchanged. ADDENDUM-2 4.1 now has the installer add the monitor's `PreToolUse` hook, and the merge keeps the existing entries. So the test fails on the new, specified behavior. The test is left as it is; the tests workstream (Raunak) should update it to check that the existing entries are kept and the monitor entry is added.
2. **Resolved 2026-12-19** by the same update. `tests/app/gaps.test.ts` "returns gaps unchanged when valid" and `tests/app/handlers.test.ts` "reads the context issue as the user and returns gaps and applied rules" compare gaps with exact equality. ADDENDUM-2 3.1 adds a required `recommended` field, which `cleanGap` sets to 0 when the model omits it, so both now fail only on `+ "recommended": 0`. The tests are left as they are for the tests workstream to update.

