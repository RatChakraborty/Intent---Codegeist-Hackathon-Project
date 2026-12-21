# Requests to other workstreams

1. **Project owner (HUMAN):** a Jira API token for `one-atlas-ywfp.atlassian.net` and the production web trigger URL and token, so D5 and D8 can be checked against the real site (`STATUS.md`).
2. **Product, optional:** `monitor.log.jsonl` writes `"file": "-"` for Bash calls. The dashboard handles it, but an empty string would match the field description in the spec (A.2.2). No change needed for Codegeist.
