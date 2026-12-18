// Runs Intent's real findGaps (src/core/gaps.ts) with an AskJson backed by the Claude Code CLI.
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { findGaps } from '/home/user/Intent---Codegeist-Hackathon-Project/src/core/gaps';
import { buildSpec } from '/home/user/Intent---Codegeist-Hackathon-Project/src/core/spec';
import type { AskJson, Ticket, Answer } from '/home/user/Intent---Codegeist-Hackathon-Project/src/core/types';

const ask: AskJson = async (model, system, user, _name, schema) => {
  const out = execFileSync('claude', ['-p', '--model', model, '--system-prompt', system, '--json-schema', JSON.stringify(schema),
    '--setting-sources', 'project', '--strict-mcp-config', '--no-session-persistence', '--tools', '', '--output-format', 'json'],
    { input: user, cwd: '/tmp', maxBuffer: 1 << 24 }).toString();
  return JSON.parse(out).structured_output;
};

const [mode, ticketFile, ctxFile, outFile, answersFile] = process.argv.slice(2);
const ticket: Ticket = JSON.parse(readFileSync(ticketFile, 'utf8'));
if (mode === 'gaps') {
  findGaps(ticket, [], ask, readFileSync(ctxFile, 'utf8')).then((r) => writeFileSync(outFile, JSON.stringify(r, null, 2)));
} else {
  const answers: Answer[] = JSON.parse(readFileSync(answersFile, 'utf8'));
  writeFileSync(outFile, JSON.stringify(buildSpec(ticket, answers, [], new Date().toISOString().replace(/\.\d+Z$/, 'Z')), null, 2) + '\n');
}
