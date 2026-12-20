#!/usr/bin/env bash
# Makes a fresh demo repository: the Taskboard service with the Intent checker installed.
# Usage: new_run.sh [development|production] [--spec-from-clipboard | --spec FILE]
set -eu
ENVIRONMENT="${1:-production}"; shift || true
SPEC_MODE=""; SPEC_FILE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --spec-from-clipboard) SPEC_MODE=clipboard ;;
    --spec) SPEC_MODE=file; SPEC_FILE="$2"; shift ;;
    *) echo "unknown option $1"; exit 2 ;;
  esac
  shift
done
case "$ENVIRONMENT" in development|production) ;; *) echo "environment must be development or production"; exit 2 ;; esac

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
. "$HOME/.intent-demo/env"
u="INTENT_URL_$ENVIRONMENT"; t="INTENT_TOKEN_$ENVIRONMENT"
URL="${!u:-}"; TOKEN="${!t:-}"
[ -n "$URL" ] && [ -n "$TOKEN" ] || { echo "Fill in the $ENVIRONMENT values in ~/.intent-demo/env first"; exit 1; }

RUN="$HOME/intent-demo/run-$(date +%m%d-%H%M%S)"
mkdir -p "$RUN"
git -C "$REPO" fetch -q origin experiment
git -C "$REPO" archive origin/experiment experiment/service | tar -x -C "$RUN" --strip-components=2
cd "$RUN"
git init -q && git add -A && git -c user.name=demo -c user.email=demo@example.com commit -qm "Taskboard starting code"
# MONITOR_MODEL=intent-monitor:v1 uses the 4B Monitor (better recall; use it only when probe.sh shows
# checks under about 5 s). Without it the installer picks the fine-tuned 2B if installed.
python3 "$REPO/checker/install.py" "$RUN" --url "$URL" --token "$TOKEN" ${MONITOR_MODEL:+--monitor-model "$MONITOR_MODEL"} | sed 's/^Intent checker installed in .* (/Models: (/' 
# Demo machines vary: allow 15 s per Monitor check (the hook itself is killed at 20 s).
python3 - <<'PY'
import json; p = ".intent/config.json"; c = json.load(open(p)); c["monitorTimeoutSeconds"] = 15
json.dump(c, open(p, "w"), indent=2)
PY
git add -A && git -c user.name=demo -c user.email=demo@example.com commit -qm "Install Intent"

if [ "$SPEC_MODE" = clipboard ]; then
  pbpaste > .intent/spec.json
elif [ "$SPEC_MODE" = file ]; then
  cp "$SPEC_FILE" .intent/spec.json
fi
if [ -n "$SPEC_MODE" ]; then
  python3 -c 'import json; d=json.load(open(".intent/spec.json")); print("Spec for", d["issueKey"], "with", len(d["decisions"]), "decisions")' \
    || { echo "That is not the spec JSON. Copy the JSON block from the Intent panel and run again."; exit 1; }
fi

echo "Warming the local models"
python3 .intent/checker/monitor.py --warm "$RUN"
CHECKER_MODEL="$(python3 -c 'import json; print(json.load(open(".intent/config.json"))["model"])')"
curl -s -m 120 http://localhost:11434/api/generate -d "{\"model\":\"$CHECKER_MODEL\",\"keep_alive\":\"60m\"}" >/dev/null || echo "Ollama is not running: open the Ollama app"

echo
echo "Ready: $RUN"
echo "Next:  cd \"$RUN\" && claude"
