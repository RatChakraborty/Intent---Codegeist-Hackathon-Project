# Questions

Contradictions between supplied tests and the spec go here.

1. `tests/checker/test_install.py::test_existing_content_survives` asserts that the installer leaves an existing `PreToolUse` hook list unchanged. ADDENDUM-2 4.1 now has the installer add the monitor's `PreToolUse` hook, and the merge keeps the existing entries. So the test fails on the new, specified behavior. The test is left as it is; the tests workstream (Raunak) should update it to check that the existing entries are kept and the monitor entry is added.
