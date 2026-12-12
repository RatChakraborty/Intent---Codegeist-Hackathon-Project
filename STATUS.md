# Status

Phase 0 code is written. Nothing has been deployed yet: this build ran in a container with no Atlassian login, no Forge app id, no site and no Ollama.

## Blocked on people

- **HUMAN setup (SPEC section 2, steps 2–4, 6–8).** Needed: `forge login`, a site with Rovo and project `INT`, Ollama with `qwen3.5:4b`, and the Forge MCP server.
- **App id.** Run `forge register intent` in this folder. It replaces the placeholder `app.id` in `manifest.yml`.
- **Deploy and install.** Run these, then do H1 (open an `INT` ticket and click "Check model"):

      npm install
      forge lint
      forge deploy --non-interactive -e development
      forge install --non-interactive --confirm-scopes --site "$FORGE_SITE" --product jira -e development

## Works (checked here)

- `npm run typecheck` passes.
- Offline manifest validation passes.

## Untested

- Everything that runs in Forge: deployment, the LLM call, the panel.
- The checker model in Ollama.
