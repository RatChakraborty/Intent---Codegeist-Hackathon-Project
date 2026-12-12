# Decisions

Small gaps in SPEC.md and ADDENDUM.md, and the option chosen.

1. **No `forge create` output existed.** The repository was empty, so the TypeScript Forge app was written by hand to match the UI Kit issue panel template. `manifest.yml` carries a placeholder `app.id`. A person runs `forge register intent` in the repository, which replaces it with a real id (see STATUS.md).
2. **TypeScript 5.9, not 7.** `npm install typescript` resolved to 7.x. It was pinned to 5.9 so that `moduleResolution: node` and the Forge bundler's TypeScript handling stay compatible.
3. **`forge lint` needs a login.** Until a person logs in, the manifest is checked offline with the Forge CLI's own `@forge/manifest` `FullValidationProcessor`, the same validators `forge lint` runs. The command is in STATUS.md.
4. **Model ids.** The spec's ids (`claude-sonnet-5-5`, `claude-haiku-5-5`) are used as written and kept in one place per prompt. The Forge LLM README lists dated ids such as `claude-sonnet-4-20250514`. The phase 0 check button prints `list()` so the real ids can be confirmed at H1. If they differ, change the constants in `src/core/gaps.ts` and `src/core/rules.ts`.
5. **Forced `tool_choice`.** Current Anthropic documentation says Claude Sonnet 5.5 and Opus 5.5 return 400 for a forced `tool_choice`. `askForJson` still forces the tool as the spec says, but if Forge returns a 400 that names `tool_choice`, it retries once with `tool_choice: 'auto'` and a line telling the model to answer only with the tool. It still throws if no tool call comes back.
6. **Evaluation with `--claude`.** The Anthropic API path uses structured outputs (`output_config.format` with the checker's verdict schema) instead of a forced tool, and the server-side refusal fallback (`fallbacks: "default"`). A refusal counts as `unsure`.
7. **Checker hook input.** If the Stop hook input is not a JSON object, the checker still writes results but never blocks. A missing `stop_hook_active` counts as false.
8. **Diff exclusions.** Lock files are matched by file name (package-lock.json, yarn.lock, pnpm-lock.yaml, poetry.lock, Cargo.lock, go.sum and similar). Binary files are those git reports as binary, or untracked files with a NUL byte or invalid UTF-8. A tracked file's diff over 50,000 characters is also skipped and marks the result incomplete.
9. **Evaluation helpers.** `eval/common.py` holds the shared loading code, and it imports `checker/check.py` by path so evaluation runs the production `call_model` and `parse_verdict`.
10. **Lazy `@forge/llm` import.** `@forge/llm` throws "Forge runtime not found" as soon as it is imported outside Forge. `askForJson` imports it on first use, so `handlers.ts` and the core modules load in plain Node and in tests.
11. **`app.rovo` metadata not added.** The manifest schema in Forge CLI 16.1.0 (the latest on npm on 2026-12-12) has no `app.rovo` field and rejects unknown app fields. Add it once the CLI accepts it, before January 5, 2027.
12. **Resolver errors.** `src/index.ts` wraps every resolver so a failure returns `{ error: message }`. The panel turns that into a readable message. The handler functions themselves keep the return shapes in SPEC 5.3 and throw on failure.
13. **Rule proposed from an answered question.** "As rule" proposes the text `<question without the trailing ?>: <answer>`. `decideRule` still decides whether it is a lasting rule.
14. **`getSpecAction` and `proposeRuleAction` errors.** Both return the same error, "Issue not found or you do not have permission to see it.", for a missing issue and for one the user cannot read.
