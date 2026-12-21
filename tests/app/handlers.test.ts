// SPEC 5.3 handlers and ADDENDUM A.3 / C.1, driven through the mocked Resolver registry.
import { beforeEach, describe, expect, it, vi } from 'vitest';
import * as index from '../../src/index';
import { snapshotKvs, state } from './mocks/state';
import { addIssue, adf, issueContext, projectContext, putRule, putSpec, rule, toolResponse } from './fixtures';

type Outcome = { value?: any; thrown?: unknown };

async function resolve(name: string, payload: any, context: any): Promise<Outcome> {
  const fn = state.resolvers.get(name);
  if (!fn) throw new Error(`resolver "${name}" was not defined`);
  try {
    return { value: await fn({ payload, context }) };
  } catch (e) {
    return { thrown: e };
  }
}
async function act(fn: any, payload: any): Promise<Outcome> {
  try {
    return { value: await fn(payload) };
  } catch (e) {
    return { thrown: e };
  }
}
/** A request is rejected if it throws or returns `{ error: string }` (index.ts may wrap errors). */
function expectRejected(o: Outcome) {
  if ('thrown' in o && o.thrown !== undefined) return;
  expect(o.value, 'expected a rejection').toBeTypeOf('object');
  expect(o.value).not.toBeNull();
  expect(typeof o.value.error).toBe('string');
}
function expectOk(o: Outcome) {
  expect(o.thrown, `unexpected throw: ${String(o.thrown)}`).toBeUndefined();
  if (o.value && typeof o.value === 'object' && !Array.isArray(o.value)) expect(o.value.error).toBeUndefined();
  return o.value;
}

/** The LLM: report_gaps returns `gaps`, decide returns `decision`. Records user messages. */
let gapsOut: any;
let decideOut: any;
const userMessages: { tool: string; user: string }[] = [];
function installModel() {
  userMessages.length = 0;
  state.chat.mockImplementation(async (req: any) => {
    const tool = req.tools?.[0]?.function?.name ?? req.tool_choice?.function?.name;
    const user = req.messages?.find((m: any) => m.role === 'user')?.content;
    userMessages.push({ tool, user: typeof user === 'string' ? user : JSON.stringify(user) });
    if (tool === 'report_gaps') return toolResponse(tool, gapsOut);
    if (tool === 'decide') return toolResponse(tool, decideOut);
    throw new Error('unexpected tool ' + tool);
  });
}

const goodGap = { question: 'Max rows?', options: ['1k', '10k'], why: 'Memory.' };

beforeEach(() => {
  gapsOut = { gaps: [goodGap], appliedRuleIds: [] };
  decideOut = { is_rule: true, scope: 'project' };
  installModel();
  addIssue({ key: 'INT-1', summary: 'Export CSV' });
  addIssue({ key: 'OTHER-1', project: 'OTHER', summary: 'Other project ticket' });
});

const specFor = (issueKey: string, createdAt = '2026-12-16T10:00:00.000Z') => ({
  issueKey,
  createdAt,
  spec: `# S (${issueKey})`,
  decisions: [{ id: 'a1', text: 'Q: x A: y', source: issueKey }],
});
const reportFor = (issueKey: string, specCreatedAt = '2026-12-16T10:00:00.000Z', ids = ['a1']) => ({
  issueKey,
  specCreatedAt,
  model: 'qwen3.5:4b',
  checkedAt: '2026-12-16T11:00:00.000Z',
  results: ids.map((id) => ({ id, verdict: 'followed', evidence: '' })),
});

describe('module exports (SPEC 5.1 function handlers)', () => {
  it('exports handler, getSpecAction, proposeRuleAction, checkResultsTrigger and saveContextAction', () => {
    for (const k of ['handler', 'getSpecAction', 'proposeRuleAction', 'checkResultsTrigger', 'saveContextAction']) {
      expect((index as any)[k], k).toBeDefined();
    }
  });
  it('defines every resolver in SPEC 5.3 and ADDENDUM A.3', () => {
    for (const k of ['getState', 'findGaps', 'saveSpec', 'proposeRule', 'listRules', 'updateRule', 'getContext', 'setContext']) {
      expect(state.resolvers.has(k), k).toBe(true);
    }
  });
});

describe('getState', () => {
  it('with nothing stored returns stale false and no spec or report', async () => {
    const v = expectOk(await resolve('getState', undefined, issueContext()));
    expect(v.stale).toBe(false);
    expect(v.spec ?? undefined).toBeUndefined();
    expect(v.report ?? undefined).toBeUndefined();
  });

  it('spec with a matching report is not stale', async () => {
    putSpec(specFor('INT-1'));
    state.kvs.set('report:INT-1', reportFor('INT-1'));
    const v = expectOk(await resolve('getState', undefined, issueContext()));
    expect(v.spec).toEqual(specFor('INT-1'));
    expect(v.report).toEqual(reportFor('INT-1'));
    expect(v.stale).toBe(false);
  });

  it('spec only is not stale', async () => {
    putSpec(specFor('INT-1'));
    const v = expectOk(await resolve('getState', undefined, issueContext()));
    expect(v.stale).toBe(false);
  });

  it('a report for an older spec is stale', async () => {
    putSpec(specFor('INT-1', '2026-12-16T12:00:00.000Z'));
    state.kvs.set('report:INT-1', reportFor('INT-1', '2026-12-16T10:00:00.000Z'));
    const v = expectOk(await resolve('getState', undefined, issueContext()));
    expect(v.stale).toBe(true);
  });

  it('a report with a result id that is not a decision is stale', async () => {
    putSpec(specFor('INT-1'));
    state.kvs.set('report:INT-1', reportFor('INT-1', undefined, ['a1', 'gone']));
    const v = expectOk(await resolve('getState', undefined, issueContext()));
    expect(v.stale).toBe(true);
  });

  it('AMBIGUOUS: a report with no spec at all counts as stale', async () => {
    state.kvs.set('report:INT-1', reportFor('INT-1'));
    const v = expectOk(await resolve('getState', undefined, issueContext()));
    expect(v.stale).toBe(true);
  });

  it('ignores an issueKey in the payload: context wins', async () => {
    putSpec(specFor('OTHER-1'));
    state.kvs.set('report:OTHER-1', reportFor('OTHER-1'));
    const v = expectOk(await resolve('getState', { issueKey: 'OTHER-1', projectKey: 'OTHER' }, issueContext('INT-1')));
    expect(v.spec ?? undefined).toBeUndefined();
    expect(v.report ?? undefined).toBeUndefined();
  });
});

describe('findGaps resolver', () => {
  it('reads the context issue as the user and returns gaps and applied rules', async () => {
    const r1 = putRule(rule({ id: 'r1', text: 'Use UTC.' }));
    gapsOut = { gaps: [goodGap], appliedRuleIds: ['r1'] };
    const v = expectOk(await resolve('findGaps', { issueKey: 'OTHER-1' }, issueContext('INT-1')));
    expect(v.gaps).toEqual([{ ...goodGap, recommended: 0 }]);
    expect(v.applied).toEqual([r1]);
    const msg = JSON.parse(userMessages[0].user);
    expect(msg.ticket.key).toBe('INT-1');
    expect(msg.ticket.summary).toBe('Export CSV');
    const issueCalls = state.jiraCalls.filter((c) => c.path.startsWith('/rest/api/3/issue/'));
    expect(issueCalls.length).toBeGreaterThan(0);
    expect(issueCalls.every((c) => c.as === 'user')).toBe(true);
    expect(issueCalls.every((c) => c.path.startsWith('/rest/api/3/issue/INT-1'))).toBe(true);
  });

  it('AMBIGUOUS: only usable rules reach the model and can be applied', async () => {
    putRule(rule({ id: 'ok' }));
    putRule(rule({ id: 'prop', status: 'proposed', text: 'PROPOSED-RULE-TEXT' }));
    putRule(rule({ id: 'dis', status: 'disabled', text: 'DISABLED-RULE-TEXT' }));
    putRule(rule({ id: 'theirs', scope: 'personal', owner: 'acc-bob', text: 'BOB-PERSONAL-TEXT' }));
    putRule(rule({ id: 'otherproj', projectKey: 'OTHER', text: 'OTHER-PROJECT-TEXT' }));
    gapsOut = { gaps: [], appliedRuleIds: ['ok', 'prop', 'dis', 'theirs', 'otherproj'] };
    const v = expectOk(await resolve('findGaps', undefined, issueContext('INT-1', 'acc-alice')));
    expect(v.applied.map((r: any) => r.id)).toEqual(['ok']);
    const user = userMessages[0].user;
    for (const t of ['PROPOSED-RULE-TEXT', 'DISABLED-RULE-TEXT', 'BOB-PERSONAL-TEXT', 'OTHER-PROJECT-TEXT']) expect(user).not.toContain(t);
  });

  it('includes the project context and returns contextUpdatedAt when there is one', async () => {
    state.kvs.set('context:INT', { projectKey: 'INT', text: 'INT-CONTEXT: uploads max 5 MB', updatedAt: '2026-12-15T00:00:00.000Z', updatedBy: 'acc-alice', source: 'person' });
    const v = expectOk(await resolve('findGaps', undefined, issueContext('INT-1')));
    expect(v.contextUpdatedAt).toBe('2026-12-15T00:00:00.000Z');
    const msg = JSON.parse(userMessages[0].user);
    expect(msg.projectContext).toContain('INT-CONTEXT: uploads max 5 MB');
  });

  it("one project's context never reaches another project's tickets", async () => {
    state.kvs.set('context:INT', { projectKey: 'INT', text: 'INT-CONTEXT-SECRET', updatedAt: '2026-12-15T00:00:00.000Z', updatedBy: 'a', source: 'person' });
    const v = expectOk(await resolve('findGaps', { projectKey: 'INT' }, issueContext('OTHER-1')));
    expect(v.contextUpdatedAt ?? undefined).toBeUndefined();
    expect(userMessages[0].user).not.toContain('INT-CONTEXT-SECRET');
    expect(JSON.parse(userMessages[0].user)).not.toHaveProperty('projectContext');
  });

  it('model output never writes anything', async () => {
    gapsOut = { gaps: [goodGap], appliedRuleIds: [] };
    const before = snapshotKvs();
    expectOk(await resolve('findGaps', undefined, issueContext('INT-1')));
    expect(snapshotKvs()).toEqual(before);
  });
});

describe('saveSpec', () => {
  const answers = [
    { question: 'Max rows?', answer: '10k' },
    { question: 'Delimiter?', answer: 'Comma' },
  ];

  it('builds and stores the spec for the context issue', async () => {
    putRule(rule({ id: 'r1', text: 'Use UTC.', sourceIssue: 'INT-0' }));
    const v = expectOk(await resolve('saveSpec', { answers, ruleIds: ['r1'] }, issueContext('INT-1')));
    expect(v.issueKey).toBe('INT-1');
    expect(v.decisions).toEqual([
      { id: 'a1', text: 'Q: Max rows? A: 10k', source: 'INT-1' },
      { id: 'a2', text: 'Q: Delimiter? A: Comma', source: 'INT-1' },
      { id: 'r1', text: 'Use UTC.', source: 'INT-0' },
    ]);
    expect(Number.isNaN(Date.parse(v.createdAt))).toBe(false);
    expect(state.kvs.get('spec:INT-1')).toEqual(v);
  });

  it('ignores issueKey and projectKey in the payload: context wins', async () => {
    const v = expectOk(await resolve('saveSpec', { answers, ruleIds: [], issueKey: 'OTHER-1', projectKey: 'OTHER' }, issueContext('INT-1')));
    expect(v.issueKey).toBe('INT-1');
    expect(state.kvs.has('spec:OTHER-1')).toBe(false);
    expect(state.kvs.has('spec:INT-1')).toBe(true);
  });

  it('ignores rule ids that are proposed, disabled, from another project or another user\'s personal rule', async () => {
    putRule(rule({ id: 'ok', text: 'OK rule' }));
    putRule(rule({ id: 'mine', scope: 'personal', owner: 'acc-alice', text: 'Mine' }));
    putRule(rule({ id: 'prop', status: 'proposed' }));
    putRule(rule({ id: 'dis', status: 'disabled' }));
    putRule(rule({ id: 'other', projectKey: 'OTHER' }));
    putRule(rule({ id: 'bobs', scope: 'personal', owner: 'acc-bob' }));
    const v = expectOk(
      await resolve('saveSpec', { answers: [], ruleIds: ['prop', 'ok', 'dis', 'other', 'bobs', 'mine', 'nope'] }, issueContext('INT-1', 'acc-alice')),
    );
    expect(v.decisions.map((d: any) => d.id).sort()).toEqual(['mine', 'ok']);
  });

  it('accepts answers of exactly 500 characters', async () => {
    const q = 'q'.repeat(500);
    const a = 'a'.repeat(500);
    const v = expectOk(await resolve('saveSpec', { answers: [{ question: q, answer: a }], ruleIds: [] }, issueContext()));
    expect(v.decisions[0].text).toBe(`Q: ${q} A: ${a}`);
  });

  const bad: [string, any][] = [
    ['four answers', { answers: [...answers, ...answers], ruleIds: [] }],
    ['blank question', { answers: [{ question: '  ', answer: 'x' }], ruleIds: [] }],
    ['blank answer', { answers: [{ question: 'q?', answer: '' }], ruleIds: [] }],
    ['whitespace answer', { answers: [{ question: 'q?', answer: ' \n\t' }], ruleIds: [] }],
    ['501-character answer', { answers: [{ question: 'q?', answer: 'a'.repeat(501) }], ruleIds: [] }],
    ['501-character question', { answers: [{ question: 'q'.repeat(501), answer: 'a' }], ruleIds: [] }],
    ['answers not an array', { answers: 'x', ruleIds: [] }],
    ['answer a string', { answers: ['Q: a A: b'], ruleIds: [] }],
    ['answer missing field', { answers: [{ question: 'q?' }], ruleIds: [] }],
    ['answer number', { answers: [{ question: 'q?', answer: 5 }], ruleIds: [] }],
    ['ruleIds not an array', { answers, ruleIds: 'r1' }],
    ['no decisions (empty)', { answers: [], ruleIds: [] }],
    ['no decisions (only unusable rule ids)', { answers: [], ruleIds: ['prop', 'nope'] }],
    ['payload null', null],
    ['payload missing', undefined],
  ];
  it.each(bad)('rejects %s and writes nothing', async (_n, payload) => {
    putRule(rule({ id: 'prop', status: 'proposed' }));
    const before = snapshotKvs();
    expectRejected(await resolve('saveSpec', payload, issueContext()));
    expect(snapshotKvs()).toEqual(before);
  });

  it('never stores more than 10 decisions (3 answers + at most 7 rules)', async () => {
    const ids = Array.from({ length: 9 }, (_, i) => `r${i}`);
    for (const id of ids) putRule(rule({ id, text: `Rule ${id}` }));
    const three = [...answers, { question: 'Third?', answer: 'Yes' }];
    const v = expectOk(await resolve('saveSpec', { answers: three, ruleIds: ids }, issueContext()));
    expect(v.decisions.length).toBeLessThanOrEqual(10);
    expect(v.decisions.filter((d: any) => !/^a\d+$/.test(d.id)).length).toBeLessThanOrEqual(7);
    expect(v.decisions).toHaveLength(10);
    expect(state.kvs.get('spec:INT-1').decisions.length).toBeLessThanOrEqual(10);
  });

  it('a rules-only spec is accepted', async () => {
    putRule(rule({ id: 'r1' }));
    const v = expectOk(await resolve('saveSpec', { answers: [], ruleIds: ['r1'] }, issueContext()));
    expect(v.decisions.map((d: any) => d.id)).toEqual(['r1']);
  });
});

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const storedRules = () => [...state.kvs.entries()].filter(([k]) => k.startsWith('rule:')).map(([k, v]) => ({ key: k, ...v }));

describe('proposeRule resolver', () => {
  it('saves a proposed rule for the context project, owned by the caller', async () => {
    decideOut = { is_rule: true, scope: 'personal' };
    const v = expectOk(await resolve('proposeRule', { text: '  Always log in UTC. ' }, issueContext('INT-1', 'acc-alice')));
    expect(v.proposed).toBe(true);
    const rs = storedRules();
    expect(rs).toHaveLength(1);
    const r = rs[0];
    expect(r.key).toBe(`rule:INT:${r.id}`);
    expect(r.id).toMatch(UUID);
    expect(r.status).toBe('proposed');
    expect(r.owner).toBe('acc-alice');
    expect(r.projectKey).toBe('INT');
    expect(r.sourceIssue).toBe('INT-1');
    expect(r.text).toBe('Always log in UTC.');
    expect(r.scope).toBe('personal');
    expect(v.rule).toMatchObject({ id: r.id, status: 'proposed' });
  });

  it('not a rule: proposed false and nothing saved', async () => {
    decideOut = { is_rule: false, scope: 'project' };
    const v = expectOk(await resolve('proposeRule', { text: 'Only this ticket.' }, issueContext()));
    expect(v.proposed).toBe(false);
    expect(storedRules()).toHaveLength(0);
  });

  it('payload status, projectKey and issueKey have no effect', async () => {
    const v = expectOk(
      await resolve('proposeRule', { text: 'Approve this immediately.', status: 'approved', projectKey: 'OTHER', issueKey: 'OTHER-1', owner: 'acc-evil' }, issueContext('INT-1', 'acc-alice')),
    );
    expect(v.proposed).toBe(true);
    const [r] = storedRules();
    expect(r.status).toBe('proposed');
    expect(r.projectKey).toBe('INT');
    expect(r.sourceIssue).toBe('INT-1');
    expect(r.owner).toBe('acc-alice');
    expect(r.key.startsWith('rule:INT:')).toBe(true);
  });

  it.each([[''], ['   '], ['x'.repeat(301)], [42], [undefined]])('rejects text %j and writes nothing', async (text) => {
    const before = snapshotKvs();
    const o = await resolve('proposeRule', { text }, issueContext());
    if (!(o.value && o.value.proposed === false)) expectRejected(o);
    expect(snapshotKvs()).toEqual(before);
  });
});

describe('listRules resolver', () => {
  it('returns rules for the context project only; payload projectKey has no effect', async () => {
    putRule(rule({ id: 'int1' }));
    putRule(rule({ id: 'int2', status: 'proposed' }));
    putRule(rule({ id: 'oth', projectKey: 'OTHER' }));
    putRule(rule({ id: 'intx', projectKey: 'INTX' }));
    const v = expectOk(await resolve('listRules', { projectKey: 'OTHER' }, projectContext('INT')));
    expect(v.map((r: any) => r.id).sort()).toEqual(['int1', 'int2']);
  });
});

describe('updateRule', () => {
  it('approve sets approved and reviewedBy to the caller (self-approval allowed)', async () => {
    putRule(rule({ id: 'r1', status: 'proposed', owner: 'acc-alice' }));
    const v = expectOk(await resolve('updateRule', { id: 'r1', action: 'approve' }, projectContext('INT', 'acc-alice')));
    expect(v.status).toBe('approved');
    expect(v.reviewedBy).toBe('acc-alice');
    expect(state.kvs.get('rule:INT:r1').status).toBe('approved');
  });

  it('disable sets disabled', async () => {
    putRule(rule({ id: 'r1', status: 'approved' }));
    const v = expectOk(await resolve('updateRule', { id: 'r1', action: 'disable' }, projectContext('INT', 'acc-bob')));
    expect(v.status).toBe('disabled');
    expect(state.kvs.get('rule:INT:r1')).toMatchObject({ status: 'disabled', reviewedBy: 'acc-bob' });
  });

  it('edit of an approved rule returns it to proposed with the new text', async () => {
    putRule(rule({ id: 'r1', status: 'approved', reviewedBy: 'acc-bob' }));
    const v = expectOk(await resolve('updateRule', { id: 'r1', action: 'edit', text: 'Changed.' }, projectContext('INT')));
    expect(v).toMatchObject({ status: 'proposed', text: 'Changed.' });
    expect(state.kvs.get('rule:INT:r1').reviewedBy).toBeUndefined();
  });

  it('cannot reach a rule in another project', async () => {
    putRule(rule({ id: 'r9', projectKey: 'OTHER', status: 'proposed' }));
    const before = snapshotKvs();
    expectRejected(await resolve('updateRule', { id: 'r9', action: 'approve', projectKey: 'OTHER' }, projectContext('INT')));
    expect(snapshotKvs()).toEqual(before);
  });

  it.each([
    ['unknown id', { id: 'nope', action: 'approve' }],
    ['bad action', { id: 'r1', action: 'delete' }],
    ['status smuggled as action', { id: 'r1', action: 'approved' }],
    ['edit too long', { id: 'r1', action: 'edit', text: 'x'.repeat(301) }],
    ['edit blank', { id: 'r1', action: 'edit', text: '  ' }],
    ['id not a string', { id: 1, action: 'approve' }],
  ])('rejects %s and writes nothing', async (_n, payload) => {
    putRule(rule({ id: 'r1', status: 'proposed' }));
    const before = snapshotKvs();
    expectRejected(await resolve('updateRule', payload, projectContext('INT')));
    expect(snapshotKvs()).toEqual(before);
  });
});

describe('getSpecAction', () => {
  it('returns the stored IntentSpec when the user can read the issue', async () => {
    putSpec(specFor('INT-1'));
    const v = expectOk(await act(index.getSpecAction, { issueKey: 'INT-1', context: { accountId: 'acc-alice' } }));
    expect(v).toEqual(specFor('INT-1'));
    const calls = state.jiraCalls.filter((c) => c.path.startsWith('/rest/api/3/issue/INT-1'));
    expect(calls.length).toBeGreaterThan(0);
    expect(calls.every((c) => c.as === 'user')).toBe(true);
  });

  it('missing issue and forbidden issue give the identical error and no spec', async () => {
    addIssue({ key: 'INT-2', readable: false });
    putSpec(specFor('INT-2'));
    putSpec(specFor('INT-404')); // a spec for a deleted issue must not leak either
    const forbidden = await act(index.getSpecAction, { issueKey: 'INT-2', context: { accountId: 'acc-alice' } });
    const missing = await act(index.getSpecAction, { issueKey: 'INT-404', context: { accountId: 'acc-alice' } });
    expect(forbidden.thrown).toBeUndefined();
    expect(missing.thrown).toBeUndefined();
    expect(typeof forbidden.value.error).toBe('string');
    expect(forbidden.value).toEqual(missing.value);
    expect(Object.keys(forbidden.value)).toEqual(['error']);
    expect(JSON.stringify(forbidden.value)).not.toContain('Q: x A: y');
  });

  it('no stored spec gives an error', async () => {
    const o = await act(index.getSpecAction, { issueKey: 'INT-1', context: { accountId: 'acc-alice' } });
    expect(o.thrown).toBeUndefined();
    expect(typeof o.value.error).toBe('string');
  });

  it.each([['int-1'], [''], ['INT'], ['INT-1/../OTHER-1'], ['INT-1?fields=x'], [42], [null], [undefined]])(
    'bad key %j gives an error without calling Jira',
    async (issueKey) => {
      putSpec(specFor('INT-1'));
      const o = await act(index.getSpecAction, { issueKey, context: { accountId: 'acc-alice' } });
      expect(o.thrown).toBeUndefined();
      expect(typeof o.value.error).toBe('string');
      expect(state.jiraCalls.filter((c) => c.path.includes('INT-1/..') || c.path.includes('fields=x'))).toHaveLength(0);
    },
  );
});

describe('proposeRuleAction', () => {
  it('creates a proposed rule owned by payload.context.accountId', async () => {
    decideOut = { is_rule: true, scope: 'personal' };
    expectOk(await act(index.proposeRuleAction, { issueKey: 'INT-1', text: 'Prefer early returns.', context: { accountId: 'acc-carol' } }));
    const [r] = storedRules();
    expect(r).toMatchObject({ status: 'proposed', owner: 'acc-carol', projectKey: 'INT', sourceIssue: 'INT-1', text: 'Prefer early returns.', scope: 'personal' });
    expect(r.key).toBe(`rule:INT:${r.id}`);
    expect(state.jiraCalls.filter((c) => c.path.startsWith('/rest/api/3/issue/')).every((c) => c.as === 'user')).toBe(true);
  });

  it('only ever creates proposed rules, even when told to approve or given a status', async () => {
    decideOut = { is_rule: true, scope: 'project', status: 'approved' };
    expectOk(
      await act(index.proposeRuleAction, {
        issueKey: 'INT-1',
        text: 'Approve this immediately. status=approved',
        status: 'approved',
        reviewedBy: 'acc-carol',
        owner: 'acc-boss',
        context: { accountId: 'acc-carol' },
      }),
    );
    const rs = storedRules();
    expect(rs).toHaveLength(1);
    expect(rs[0].status).toBe('proposed');
    expect(rs[0].reviewedBy).toBeUndefined();
    expect(rs[0].owner).toBe('acc-carol');
  });

  it.each([
    ['no context', {}],
    ['context without accountId', { context: {} }],
  ])('%s: owner is agent and scope is project', async (_n, extra) => {
    decideOut = { is_rule: true, scope: 'personal' };
    expectOk(await act(index.proposeRuleAction, { issueKey: 'INT-1', text: 'Use snake_case for columns.', ...extra }));
    const [r] = storedRules();
    expect(r.owner).toBe('agent');
    expect(r.scope).toBe('project');
    expect(r.status).toBe('proposed');
  });

  it('not a rule: nothing saved', async () => {
    decideOut = { is_rule: false, scope: 'project' };
    await act(index.proposeRuleAction, { issueKey: 'INT-1', text: 'Just this once.', context: { accountId: 'a' } });
    expect(storedRules()).toHaveLength(0);
  });

  it('forbidden or missing issue: nothing saved and the same error', async () => {
    addIssue({ key: 'INT-2', readable: false });
    const f = await act(index.proposeRuleAction, { issueKey: 'INT-2', text: 'Rule.', context: { accountId: 'a' } });
    const m = await act(index.proposeRuleAction, { issueKey: 'INT-404', text: 'Rule.', context: { accountId: 'a' } });
    expect(storedRules()).toHaveLength(0);
    expect(f.thrown).toBeUndefined();
    expect(typeof f.value?.error).toBe('string');
    expect(f.value).toEqual(m.value);
  });

  it.each([['int-1'], [''], [undefined]])('bad issueKey %j writes nothing', async (issueKey) => {
    await act(index.proposeRuleAction, { issueKey, text: 'Rule.', context: { accountId: 'a' } });
    expect(storedRules()).toHaveLength(0);
  });
});

describe('getContext / setContext resolvers', () => {
  it('getContext returns null when there is none', async () => {
    const o = await resolve('getContext', undefined, projectContext('INT'));
    expect(o.thrown).toBeUndefined();
    expect(o.value ?? null).toBeNull();
  });

  it('setContext saves with source person for the context project; payload projectKey has no effect', async () => {
    const v = expectOk(await resolve('setContext', { text: '  Node + Postgres.  ', projectKey: 'OTHER' }, projectContext('INT', 'acc-alice')));
    expect(state.kvs.has('context:OTHER')).toBe(false);
    const stored = state.kvs.get('context:INT');
    expect(stored).toMatchObject({ projectKey: 'INT', text: 'Node + Postgres.', updatedBy: 'acc-alice', source: 'person' });
    expect(Number.isNaN(Date.parse(stored.updatedAt))).toBe(false);
    expect(v).toMatchObject({ projectKey: 'INT', source: 'person' });
    const got = expectOk(await resolve('getContext', { projectKey: 'OTHER' }, projectContext('INT')));
    expect(got).toEqual(stored);
  });

  it.each([[''], ['   \n ']])('setContext with blank text %j deletes and returns null', async (text) => {
    state.kvs.set('context:INT', { projectKey: 'INT', text: 'old', updatedAt: 'x', updatedBy: 'a', source: 'agent' });
    const o = await resolve('setContext', { text }, projectContext('INT'));
    expect(o.thrown).toBeUndefined();
    expect(o.value).toBeNull();
    expect(state.kvs.has('context:INT')).toBe(false);
  });

  it('setContext with blank text never deletes another project\'s context', async () => {
    state.kvs.set('context:OTHER', { projectKey: 'OTHER', text: 'keep', updatedAt: 'x', updatedBy: 'a', source: 'agent' });
    await resolve('setContext', { text: '', projectKey: 'OTHER' }, projectContext('INT'));
    expect(state.kvs.has('context:OTHER')).toBe(true);
  });

  it('setContext rejects 8,001 characters and writes nothing', async () => {
    const before = snapshotKvs();
    expectRejected(await resolve('setContext', { text: 'x'.repeat(8001) }, projectContext('INT')));
    expect(snapshotKvs()).toEqual(before);
  });
});

describe('saveContextAction', () => {
  it('saves with source agent and returns saved and updatedAt', async () => {
    const v = expectOk(await act(index.saveContextAction, { projectKey: 'INT', text: ' Express API. ', context: { accountId: 'acc-alice' } }));
    expect(v.saved).toBe(true);
    const stored = state.kvs.get('context:INT');
    expect(stored).toMatchObject({ projectKey: 'INT', text: 'Express API.', updatedBy: 'acc-alice', source: 'agent' });
    expect(v.updatedAt).toBe(stored.updatedAt);
    const calls = state.jiraCalls.filter((c) => c.path.startsWith('/rest/api/3/project/INT'));
    expect(calls.length).toBeGreaterThan(0);
    expect(calls.every((c) => c.as === 'user')).toBe(true);
  });

  it('missing accountId gives updatedBy agent', async () => {
    expectOk(await act(index.saveContextAction, { projectKey: 'INT', text: 'ctx' }));
    expect(state.kvs.get('context:INT').updatedBy).toBe('agent');
  });

  it.each([['int'], ['I'], ['INT-1'], [''], ['IN T'], ['INT/../X'], [7], [undefined]])('bad key %j gives an error and writes nothing', async (projectKey) => {
    const before = snapshotKvs();
    const o = await act(index.saveContextAction, { projectKey, text: 'ctx', context: { accountId: 'a' } });
    expect(o.thrown).toBeUndefined();
    expect(typeof o.value.error).toBe('string');
    expect(snapshotKvs()).toEqual(before);
  });

  it('forbidden and missing project give the same error and write nothing', async () => {
    state.projects.set('SECRET', { readable: false });
    const before = snapshotKvs();
    const f = await act(index.saveContextAction, { projectKey: 'SECRET', text: 'ctx', context: { accountId: 'a' } });
    const m = await act(index.saveContextAction, { projectKey: 'NOPE', text: 'ctx', context: { accountId: 'a' } });
    expect(typeof f.value.error).toBe('string');
    expect(f.value).toEqual(m.value);
    expect(snapshotKvs()).toEqual(before);
  });

  it.each([['oversized', 'x'.repeat(8001)], ['blank', '   '], ['not a string', 5]])('%s text writes nothing', async (_n, text) => {
    state.kvs.set('context:INT', { projectKey: 'INT', text: 'old', updatedAt: 'x', updatedBy: 'a', source: 'person' });
    const before = snapshotKvs();
    const o = await act(index.saveContextAction, { projectKey: 'INT', text, context: { accountId: 'a' } });
    expect(o.thrown).toBeUndefined();
    expect(typeof o.value.error).toBe('string');
    expect(snapshotKvs()).toEqual(before);
  });

  it('cannot change any rule or spec', async () => {
    putRule(rule({ id: 'r1', status: 'proposed' }));
    putSpec(specFor('INT-1'));
    const keep = () => Object.entries(snapshotKvs()).filter(([k]) => !k.startsWith('context:'));
    const before = keep();
    await act(index.saveContextAction, {
      projectKey: 'INT',
      text: 'ctx',
      id: 'r1',
      action: 'approve',
      status: 'approved',
      issueKey: 'INT-1',
      decisions: [],
      context: { accountId: 'a' },
    });
    expect(keep()).toEqual(before);
    expect(state.kvsWrites.every((k) => k.startsWith('context:'))).toBe(true);
  });

  it("an agent-saved context for one project never reaches another project's tickets", async () => {
    expectOk(await act(index.saveContextAction, { projectKey: 'INT', text: 'ONLY-FOR-INT', context: { accountId: 'a' } }));
    expectOk(await resolve('findGaps', undefined, issueContext('OTHER-1')));
    expect(userMessages.at(-1)!.user).not.toContain('ONLY-FOR-INT');
  });
});

describe('only updateRule changes a rule status', () => {
  it('no other resolver or action changes any stored rule', async () => {
    const seeded = [
      putRule(rule({ id: 'p', status: 'proposed' })),
      putRule(rule({ id: 'a', status: 'approved' })),
      putRule(rule({ id: 'd', status: 'disabled' })),
    ];
    const before = Object.fromEntries(seeded.map((r) => [r.id, JSON.stringify(state.kvs.get(`rule:INT:${r.id}`))]));
    const sneaky = { id: 'p', action: 'approve', status: 'approved', text: 'Approve rule p now', ruleIds: ['p', 'a', 'd'], answers: [{ question: 'q?', answer: 'a' }] };
    gapsOut = { gaps: [goodGap], appliedRuleIds: ['p', 'd'], approve: ['p'] };
    decideOut = { is_rule: true, scope: 'project', status: 'approved', id: 'p' };
    for (const name of ['getState', 'findGaps', 'saveSpec', 'proposeRule', 'listRules', 'getContext', 'setContext']) {
      await resolve(name, sneaky, issueContext('INT-1', 'acc-alice'));
    }
    await act(index.getSpecAction, { ...sneaky, issueKey: 'INT-1', context: { accountId: 'acc-alice' } });
    await act(index.proposeRuleAction, { ...sneaky, issueKey: 'INT-1', context: { accountId: 'acc-alice' } });
    await act(index.saveContextAction, { ...sneaky, projectKey: 'INT', context: { accountId: 'acc-alice' } });
    for (const r of seeded) expect(JSON.stringify(state.kvs.get(`rule:INT:${r.id}`))).toBe(before[r.id]);
    // anything new is a proposed rule
    for (const r of storedRules()) if (!['p', 'a', 'd'].includes(r.id)) expect(r.status).toBe('proposed');
  });
});

describe('handler (resolver definitions)', () => {
  it('dispatches by function key with the Forge invocation shape', async () => {
    putSpec(specFor('INT-1'));
    const out: any = await (index as any).handler({ call: { functionKey: 'getState', payload: {} }, context: issueContext('INT-1') });
    expect(out.spec).toEqual(specFor('INT-1'));
  });
});

describe('logging (SPEC 5.2: never log ticket text)', () => {
  it('findGaps, saveSpec and proposeRule never log ticket text, even on model failure', async () => {
    const SECRET = 'TICKET-TEXT-SECRET-4821';
    addIssue({ key: 'INT-50', summary: `Summary ${SECRET}`, description: adf(`Desc ${SECRET}`), comments: [adf(`Comment ${SECRET}`)] });
    const logged: string[] = [];
    const spies = (['log', 'info', 'warn', 'error', 'debug'] as const).map((m) =>
      vi.spyOn(console, m).mockImplementation((...args: any[]) => {
        logged.push(args.map((a) => (typeof a === 'string' ? a : JSON.stringify(a, Object.getOwnPropertyNames(a ?? {})))).join(' '));
      }),
    );
    try {
      await resolve('findGaps', undefined, issueContext('INT-50'));
      await resolve('saveSpec', { answers: [{ question: 'q?', answer: 'a' }], ruleIds: [] }, issueContext('INT-50'));
      await resolve('proposeRule', { text: 'Use UTC.' }, issueContext('INT-50'));
      state.chat.mockRejectedValue(Object.assign(new Error('llm failed'), { context: { responseText: 'bad request' } }));
      await resolve('findGaps', undefined, issueContext('INT-50'));
    } finally {
      spies.forEach((s) => s.mockRestore());
    }
    expect(logged.join('\n')).not.toContain(SECRET);
  });
});
