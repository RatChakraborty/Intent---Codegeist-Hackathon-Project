#!/usr/bin/env bash
# One-shot check: has the distillation work been pushed in full?
# Ready means: branch `distill` on origin has distill/REPORT.md containing the hand-over block
# (DISTILL_DASHBOARD_SPEC.md B.9) with `status: ready`.
# Prints READY plus the recommended model tags, or NOT READY plus the reason. Exit 0 when ready, 1 when not.
set -u
cd "$(git rev-parse --show-toplevel)" || exit 2
if ! git fetch -q origin distill 2>/dev/null; then
  echo "NOT READY: no distill branch on origin yet"; exit 1
fi
if ! report="$(git show origin/distill:distill/REPORT.md 2>/dev/null)"; then
  echo "NOT READY: distill branch has no distill/REPORT.md yet ($(git log -1 --format='%h %ad' --date=relative origin/distill))"; exit 1
fi
printf '%s' "$report" | python3 -c '
import re, sys
text = sys.stdin.read()
m = re.search(r"<!--\s*benchmark-handoff\s*\n(.*?)-->", text, re.S)
if not m:
    print("NOT READY: distill/REPORT.md has no benchmark-handoff block yet"); sys.exit(1)
fields = dict(re.findall(r"^\s*([a-z0-9-]+)\s*:\s*(.+?)\s*$", m.group(1), re.M))
if fields.get("status") != "ready":
    status = fields.get("status", "missing")
    print(f"NOT READY: hand-over status is {status}"); sys.exit(1)
missing = [k for k in ("monitor", "checker", "download") if not fields.get(k)]
if missing:
    print("NOT READY: hand-over block is missing " + ", ".join(missing)); sys.exit(1)
print("READY")
for k in ("monitor", "checker", "download", "sha256-monitor", "sha256-checker"):
    if fields.get(k):
        print(f"{k}: {fields[k]}")
'
