// ADDENDUM-2 4.5: the web trigger turns monitor lessons into proposed rules
import { beforeEach, describe, expect, it } from 'vitest';
import { checkResultsTrigger } from '../../src/index';
import { putRule, putSpec, rule } from './fixtures';
import { state } from './mocks/state';

const TOKEN = 'tok_lessons_trigger_test';
const lesson = (text: string, over: any = {}) => ({ category: 'sql-injection', reason: 'Unsafe.', lesson: text, ...over });
const numbered = (n: number) => Array.from({ length: n }, (_, i) => lesson(`Lesson number ${i}.`));

async function send(body: unknown, over: any = {}) {
  const res: any = await checkResultsTrigger({
    method: 'POST',
    headers: { 'x-intent-token': [TOKEN] },
    body: typeof body === 'string' ? body : JSON.stringify(body),
    ...over,
  });
  return res;
}
const upload = (lessons: unknown, issueKey: unknown = 'INT-7') => send({ kind: 'lessons', issueKey, lessons });
const rules = () => [...state.kvs.entries()].filter(([k]) => k.startsWith('rule:')).map(([, v]) => v);

beforeEach(() => {
  process.env.INTENT_TOKEN = TOKEN;
  putSpec({ issueKey: 'INT-7', createdAt: '2026-12-16T10:00:00.000Z', spec: '# s', decisions: [] });
});

describe('lessons upload', () => {
  it('creates a proposed rule with source monitor', async () => {
    const res = await upload([lesson('Build SQL only with parameterized queries.')]);
    expect(res.statusCode).toBe(200);
    expect(JSON.parse(res.body)).toMatchObject({ ok: true });
    expect(rules()).toHaveLength(1);
    expect(rules()[0]).toMatchObject({
      projectKey: 'INT', text: 'Build SQL only with parameterized queries.', scope: 'project',
      status: 'proposed', source: 'monitor', sourceIssue: 'INT-7',
    });
  });

  it('never creates anything but a proposed rule, whatever the body claims', async () => {
    await upload([lesson('Validate input.', { status: 'approved', source: 'person', reviewedBy: 'acc-alice' })]);
    expect(rules()).toHaveLength(1);
    expect(rules()[0]).toMatchObject({ status: 'proposed', source: 'monitor' });
    expect(rules()[0]).not.toHaveProperty('reviewedBy');
  });

  it('accepts 10 lessons and gives each its own rule', async () => {
    expect((await upload(numbered(10))).statusCode).toBe(200);
    expect(new Set(rules().map((r) => r.text)).size).toBe(10);
    expect(new Set(rules().map((r) => r.id)).size).toBe(10);
  });

  it('rejects 11 lessons and stores none', async () => {
    expect((await upload(numbered(11))).statusCode).toBe(400);
    expect(rules()).toEqual([]);
  });

  it.each(['proposed', 'approved', 'disabled'] as const)('does not repeat an existing %s rule', async (status) => {
    putRule(rule({ status, text: 'Validate all input.' }));
    expect((await upload([lesson('  validate ALL   input. ')])).statusCode).toBe(200);
    expect(rules()).toHaveLength(1);
    expect(rules()[0].status).toBe(status);
  });

  it('compares against every stored rule, not only the first page', async () => {
    for (let i = 0; i < 12; i++) putRule(rule({ id: `r${String(i).padStart(2, '0')}`, text: `Existing rule ${i}.` }));
    await upload([lesson('Existing rule 11.')]);
    expect(rules()).toHaveLength(12);
  });

  it('drops repeats inside one request and across requests', async () => {
    await upload([lesson('Validate input.'), lesson('validate  input.')]);
    await upload([lesson('Validate input.')]);
    expect(rules()).toHaveLength(1);
  });

  it('the same text in another project is not a repeat', async () => {
    putRule(rule({ projectKey: 'OTHER', text: 'Validate input.' }));
    await upload([lesson('Validate input.')]);
    expect(rules().map((r) => r.projectKey).sort()).toEqual(['INT', 'OTHER']);
  });

  it('keeps lessons written in a non-Latin script', async () => {
    await upload([lesson('入力を必ず検証する。'), lesson('秘密情報をログに出さない。')]);
    expect(rules()).toHaveLength(2);
  });

  it('does not touch the stored spec or report', async () => {
    const before = JSON.stringify(state.kvs.get('spec:INT-7'));
    await upload([lesson('Validate input.')]);
    expect(JSON.stringify(state.kvs.get('spec:INT-7'))).toBe(before);
    expect(state.kvs.has('report:INT-7')).toBe(false);
  });
});

describe('statuses match the check report table', () => {
  const good = { kind: 'lessons', issueKey: 'INT-7', lessons: [lesson('Validate input.')] };

  it.each([
    ['another method gives 405', good, { method: 'GET' }, 405],
    ['a wrong token gives 401', good, { headers: { 'x-intent-token': ['wrong'] } }, 401],
    ['a missing token gives 401', good, { headers: {} }, 401],
    ['an issue with no spec gives 404', { ...good, issueKey: 'INT-8' }, {}, 404],
    ['a bad issue key gives 400', { ...good, issueKey: '../INT-7' }, {}, 400],
    ['missing lessons gives 400', { kind: 'lessons', issueKey: 'INT-7' }, {}, 400],
    ['lessons that is not a list gives 400', { ...good, lessons: 'x' }, {}, 400],
    ['a lesson that is not an object gives 400', { ...good, lessons: ['x'] }, {}, 400],
    ['another kind gives 400', { ...good, kind: 'other' }, {}, 400],
    ['invalid JSON gives 400', '{"kind":"lessons"', {}, 400],
  ] as [string, unknown, any, number][])('%s and stores no rule', async (_name, body, over, status) => {
    expect((await send(body, over)).statusCode).toBe(status);
    expect(rules()).toEqual([]);
  });
});
