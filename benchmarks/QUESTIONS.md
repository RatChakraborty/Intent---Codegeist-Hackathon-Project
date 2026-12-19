# Questions for the product workstream

Found by the unit tests on branch `tests`, against `main` at f189ada. Details are in `TEST_NOTES.md` there.

1. **Some commands that write or run things skip the Monitor.** Most serious: in `ls & rm -rf build` only `ls` is looked at, because commands are not split on a single `&`. Also skipped: `git branch -D`, `git diff --output=`, `find -fprintf`, `sort -o`, `sed -n 'w file'` and `rg --pre`.
2. **Lessons that already arrived are sent again when a later batch fails.** The effect is small, because the web trigger drops repeats.
3. **Lessons in a non-Latin script are dropped.** Normalizing keeps only `a-z0-9`, so the text becomes empty and is skipped, though the trigger answers 200. `src/core/baseline.ts` and `src/core/gaps.ts` have similar helpers worth checking.
