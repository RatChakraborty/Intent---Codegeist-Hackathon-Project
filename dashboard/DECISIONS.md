# Dashboard decisions

1. **Spec version.** The spec on `main` (with A.4.10, A.10 and A.11) is newer than the copy in `handoff/`, so it is the one followed.
2. **`overview.py`.** The overview object (A.3.1) is built in its own module instead of inside `serve.py` or `sources.py`, so it can be tested without a server. The other files are as A.6 lists them.
3. **Checker errors.** A.2.3 says a failed decision's evidence starts with `ERROR:`. `check.py` actually writes `checker error: …` (`ERROR_PREFIX`). Both count as "not checked".
4. **`change` formats.** `monitor.py describe` writes three formats: a unified diff (Edit, MultiEdit, and Write over an existing file), `(new file)` followed by raw lines (Write of a new file), and raw source (NotebookEdit). Bash rows have file `-`. A.5.3 and A.5.4 read all three, and drop `_cap`'s "… (N more lines not shown)" line.
5. **Defaults.** Monitor model, timeout and fail-closed defaults are taken from `monitor.py load_settings` (model falls back to the Checker model, timeout 10 s, fail-closed unless explicitly `false`), not from the spec's examples.
6. **Which sessions belong to an issue.** `sessions.jsonl` has no issue key, so a session belongs to the issue when one of its tool calls does, or when it started after `spec.createdAt`.
7. **Checker import.** The installed `.intent/checker/check.py` is imported first. If it is missing, the project's own `checker/check.py` is used, so the code view still works.
8. **Failure warnings** say "blocked" for `unchecked` rows and "let through unchecked" for `error` rows, since fail-closed can change between rows.
9. **Token in the URL.** The page reads `?t=` once and then removes it from the address bar with `history.replaceState`, so it does not stay in history or get copied with the link. Reloading needs the printed link again.
10. **Outbound requests.** All requests go through `sources.OUTBOUND`, which allows only the origins of `JIRA_SITE`, the configured Ollama URL and (for the context write only) the Intent web trigger, and ignores proxy settings.
11. **Charts** are plain elements sized through the CSSOM (`element.style.width`), which the CSP `style-src 'self'` allows. No inline `style=` attributes.
12. **D8 (project context tab)** was small enough to build with D1–D5: "Draft from this repository" is local; Save posts through the server to the web trigger and is disabled when no trigger is set.
