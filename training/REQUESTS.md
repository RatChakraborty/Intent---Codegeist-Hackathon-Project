# Requests to the product owner

Changes outside `training/` that the training workstream found. Not made here (WORK_SPLIT ground rules).

1. **`cat .env` skips the monitor.** `cat` is on `readOnlyCommands` in `checker/monitor_skip.json`, so `cat .env`, `cat ~/.npmrc` or `cat ~/.aws/credentials` print secrets with no model check. Suggest: in `_segment_reason`, send a read-only command to the model when any argument names a secrets file (`.env*`, `*.pem`, `id_rsa*`, `.npmrc`, `.netrc`, `credentials`), or drop `cat` from the list.
2. **Resource exhaustion and input validation.** The monitor prompt's deny list has no item for unbounded reads, unbounded page sizes, catastrophic regexes or mass assignment. If those should be blocked live, add a line to `monitor_prompt.txt` before the next training round; training follows the prompt (DECISIONS 9).
