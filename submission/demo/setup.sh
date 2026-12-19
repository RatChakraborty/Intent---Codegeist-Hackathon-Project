#!/usr/bin/env bash
# One-time setup of the demo machine (macOS or Linux). Safe to run again.
set -u
ok=1
need() { command -v "$1" >/dev/null 2>&1 && echo "  ok   $1" || { echo "  MISSING $1: $2"; ok=0; }; }
echo "Checking tools"
need git     "install Xcode command line tools: xcode-select --install"
need python3 "install Python 3.10 or newer from python.org"
need ollama  "install from https://ollama.com/download, then open it once"
need claude  "install Claude Code: npm install -g @anthropic-ai/claude-code (needs Node.js), then run claude once and sign in"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null || { echo "  python3 must be 3.10 or newer"; ok=0; }

if command -v ollama >/dev/null 2>&1; then
  echo "Pulling the local models (about 4 GB the first time)"
  ollama pull qwen3.5:2b && ollama pull qwen3.5:4b || ok=0
fi

ENV_FILE="$HOME/.intent-demo/env"
if [ ! -f "$ENV_FILE" ]; then
  mkdir -p "$HOME/.intent-demo"
  cat > "$ENV_FILE" <<'T'
# Web trigger URLs and tokens for the Intent app. Never commit or show this file.
INTENT_URL_development=
INTENT_TOKEN_development=
INTENT_URL_production=
INTENT_TOKEN_production=
T
  chmod 600 "$ENV_FILE"
  echo "Created $ENV_FILE. Fill in the four values (the project owner has them), then run this again."
  ok=0
else
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  for e in development production; do
    u="INTENT_URL_$e"; t="INTENT_TOKEN_$e"
    if [ -n "${!u:-}" ] && [ -n "${!t:-}" ]; then echo "  ok   $e web trigger and token"; else echo "  MISSING $e values in $ENV_FILE"; fi
  done
fi

if command -v claude >/dev/null 2>&1; then
  if claude mcp list 2>/dev/null | grep -q '^intent'; then
    echo "  ok   intent MCP server in Claude Code"
  else
    echo "Adding the Intent MCP server to Claude Code (sign in with /mcp inside claude)"
    claude mcp add --scope user --transport http intent https://mcp.atlassian.com/forge/d0c666bf-b0cf-4669-82c3-73c5f9a2793b || true
  fi
fi

[ $ok = 1 ] && echo "Setup complete." || echo "Fix the items above, then run setup.sh again."
