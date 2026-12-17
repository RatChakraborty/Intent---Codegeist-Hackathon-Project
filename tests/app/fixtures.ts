import { vi } from 'vitest';
import { state, type FakeIssue } from './mocks/state';

export type Ticket = { key: string; project: string; summary: string; description: string; comments: string[] };
export type Rule = {
  id: string; projectKey: string; text: string;
  scope: 'personal' | 'project'; owner: string;
  status: 'proposed' | 'approved' | 'disabled';
  sourceIssue: string; createdAt: string; reviewedBy?: string;
};

export const NOW = '2026-12-16T10:00:00.000Z';

export function ticket(over: Partial<Ticket> = {}): Ticket {
  return {
    key: 'INT-1',
    project: 'INT',
    summary: 'Add CSV export',
    description: 'Users can export the report table as CSV.',
    comments: ['Please keep it simple.'],
    ...over,
  };
}

export function rule(over: Partial<Rule> = {}): Rule {
  return {
    id: 'r1',
    projectKey: 'INT',
    text: 'All timestamps are stored in UTC.',
    scope: 'project',
    owner: 'acc-alice',
    status: 'approved',
    sourceIssue: 'INT-0',
    createdAt: '2026-12-01T00:00:00.000Z',
    ...over,
  };
}

export function deepFreeze<T>(o: T): T {
  if (o && typeof o === 'object') {
    Object.freeze(o);
    for (const v of Object.values(o as any)) deepFreeze(v);
  }
  return o;
}

/** A fake AskJson that records its calls and returns `out` (or a function of the call). */
export function fakeAsk(out: any) {
  return vi.fn(async (model: string, system: string, user: string, name: string, schema: object) =>
    typeof out === 'function' ? out({ model, system, user, name, schema }) : JSON.parse(JSON.stringify(out)),
  );
}

// ---- ADF helpers ----
export const text = (t: string, marks?: any[]) => (marks ? { type: 'text', text: t, marks } : { type: 'text', text: t });
export const para = (...content: any[]) => ({ type: 'paragraph', content });
export const doc = (...content: any[]) => ({ type: 'doc', version: 1, content });
export const adf = (s: string) => doc(para(text(s)));

// ---- Fake Jira / store seeding ----
export function addIssue(over: Partial<FakeIssue> & { key: string }) {
  const project = over.project ?? over.key.split('-')[0];
  const issue: FakeIssue = {
    project,
    summary: `Summary of ${over.key}`,
    description: adf(`Description of ${over.key}`),
    comments: [],
    readable: true,
    ...over,
  };
  state.issues.set(issue.key, issue);
  if (!state.projects.has(project)) state.projects.set(project, { readable: true });
  return issue;
}

export function putRule(r: Rule) {
  state.kvs.set(`rule:${r.projectKey}:${r.id}`, JSON.parse(JSON.stringify(r)));
  return r;
}

export function putSpec(spec: any) {
  state.kvs.set(`spec:${spec.issueKey}`, JSON.parse(JSON.stringify(spec)));
  return spec;
}

/** Forge context for a Jira issue panel. */
export function issueContext(issueKey = 'INT-1', accountId = 'acc-alice') {
  const projectKey = issueKey.split('-')[0];
  return {
    accountId,
    cloudId: 'cloud-1',
    localId: 'local-1',
    moduleKey: 'intent-panel',
    extension: {
      type: 'jira:issuePanel',
      issue: { key: issueKey, id: '10001', type: 'Task', typeId: '10002' },
      project: { key: projectKey, id: '10000', type: 'software' },
    },
  };
}

/** Forge context for the Jira project page. */
export function projectContext(projectKey = 'INT', accountId = 'acc-alice') {
  return {
    accountId,
    cloudId: 'cloud-1',
    localId: 'local-2',
    moduleKey: 'intent-rules',
    extension: { type: 'jira:projectPage', project: { key: projectKey, id: '10000', type: 'software' } },
  };
}

/** A Forge LLM chat response carrying one forced tool call. */
export function toolResponse(name: string, args: any, asString = false) {
  return {
    choices: [
      {
        finish_reason: 'tool_calls',
        index: 0,
        message: {
          role: 'assistant',
          content: '',
          tool_calls: [
            { id: 'call_1', type: 'function', index: 0, function: { name, arguments: asString ? JSON.stringify(args) : args } },
          ],
        },
      },
    ],
    usage: { input_tokens: 10, output_tokens: 5, total_tokens: 15 },
  };
}
