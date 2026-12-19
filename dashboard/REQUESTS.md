# Requests to the product workstream

None blocking. Notes:

1. `check.py` writes failed-decision evidence as `checker error: …`; the dashboard spec (A.2.3) says `ERROR:`. The dashboard accepts both. Pick one in the spec.
2. `sessions.jsonl` rows have no `issueKey`. Adding it (from `spec.json` at session start) would make the per-issue session list exact.
