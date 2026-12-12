# Decisions

Small gaps in SPEC.md and ADDENDUM.md, and the option chosen.

1. **No `forge create` output existed.** The repository was empty, so the TypeScript Forge app was written by hand to match the UI Kit issue panel template. `manifest.yml` carries a placeholder `app.id`. A person runs `forge register intent` in the repository, which replaces it with a real id (see STATUS.md).
2. **TypeScript 5.9, not 7.** `npm install typescript` resolved to 7.x. It was pinned to 5.9 so that `moduleResolution: node` and the Forge bundler's TypeScript handling stay compatible.
3. **`forge lint` needs a login.** Until a person logs in, the manifest is checked offline with the Forge CLI's own `@forge/manifest` `FullValidationProcessor`, the same validators `forge lint` runs. The command is in STATUS.md.
4. **Model ids.** The spec's ids (`claude-sonnet-5-5`, `claude-haiku-5-5`) are used as written and kept in one place per prompt. The Forge LLM README lists dated ids such as `claude-sonnet-4-20250514`. The phase 0 check button prints `list()` so the real ids can be confirmed at H1. If they differ, change the constants in `src/core/gaps.ts` and `src/core/rules.ts`.
