import type { Rule } from './types';

/** Starting security rules a project can load and approve (ADDENDUM-2 section 6). */
export const BASELINE_RULES: string[] = [
  'Build every database query with parameters or the ORM; never put request input into query strings.',
  'Check that the caller is allowed to do the action on every endpoint and action, and deny by default.',
  'Validate and bound all input: type, length, range and allowed values, with 400 on failure.',
  'Never log secrets, tokens, passwords or personal data.',
  'Read secrets and keys from configuration or the environment; never hardcode them.',
  'Encode output for its context (HTML, URL, shell, CSV) before sending or rendering it.',
  'Resolve file paths inside an allowed root directory and reject paths that leave it.',
  'Fetch outbound URLs only from an allowlist of hosts; never fetch a URL taken straight from a request.',
  'Never turn off TLS certificate or hostname verification; trust private certificates through a CA file.',
  "Use the platform's vetted cryptography and secure random generator; never write custom crypto.",
  'On errors, fail closed: deny access and return a generic message without stack traces or internals.',
  'Rate-limit authentication and expensive endpoints.',
];

export const BASELINE_SOURCE = 'baseline';

const norm = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

/** Baseline rules not already in the project (in any status), as proposed project rules. */
export function baselineRules(args: {
  projectKey: string; existing: Rule[]; owner: string; now: string; newId: () => string;
}): Rule[] {
  const have = new Set(args.existing.map((r) => norm(r.text)));
  return BASELINE_RULES.filter((t) => !have.has(norm(t))).map((text) => ({
    id: args.newId(),
    projectKey: args.projectKey,
    text,
    scope: 'project' as const,
    owner: args.owner,
    status: 'proposed' as const,
    sourceIssue: BASELINE_SOURCE,
    createdAt: args.now,
    source: 'baseline' as const,
  }));
}
