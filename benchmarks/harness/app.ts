// Calls Intent's own findGaps and buildSpec from a frozen build. The model call goes through the Claude Code CLI.
// usage: node app.mjs gaps|spec INPUT.json OUTPUT.json   (bundled by run.py against each build)
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { findGaps } from 'PRODUCT/src/core/gaps';
import { buildSpec } from 'PRODUCT/src/core/spec';

const [mode, input, output] = process.argv.slice(2);
const { ticket, rules, context, answers } = JSON.parse(readFileSync(input, 'utf8'));
let cost = 0;

const ask: any = async (model: string, system: string, user: string, _tool: string, schema: object) => {
  const out = JSON.parse(execFileSync(process.env.BENCH_CLAUDE || 'claude', [
    '-p', '--model', model, '--system-prompt', system, '--json-schema', JSON.stringify(schema), '--tools', '',
    '--setting-sources', 'project', '--strict-mcp-config', '--no-session-persistence', '--output-format', 'json',
  ], { input: user, maxBuffer: 1 << 24 }).toString());
  if (!out.structured_output) throw new Error(`no structured output: ${out.subtype ?? ''}`);
  cost += out.total_cost_usd ?? 0;
  return out.structured_output;
};

const result = mode === 'gaps'
  ? await findGaps(ticket, rules, ask, context).then((r: any) => ({ ...r, cost }))
  : buildSpec(ticket, answers, rules, new Date().toISOString());
writeFileSync(output, JSON.stringify(result, null, 2) + '\n');
