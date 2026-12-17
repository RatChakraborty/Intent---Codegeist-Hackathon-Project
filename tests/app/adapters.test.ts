// SPEC 5.2 adapters: askForJson, readTicket, listRules
import { describe, expect, it } from 'vitest';
import { askForJson } from '../../src/adapters/llm';
import { readTicket } from '../../src/adapters/jira';
import { listRules } from '../../src/adapters/store';
import { state } from './mocks/state';
import { addIssue, adf, doc, para, putRule, rule, text, toolResponse } from './fixtures';

const schema = { type: 'object', properties: { ok: { type: 'boolean' } }, required: ['ok'] };

describe('askForJson', () => {
  it('forces the named tool, sets max_completion_tokens 1500 and sends no temperature or top_p', async () => {
    state.chat.mockResolvedValue(toolResponse('my_tool', { ok: true }));
    const out = await askForJson('claude-sonnet-5-5', 'SYSTEM TEXT', 'USER TEXT', 'my_tool', schema);
    expect(out).toEqual({ ok: true });
    expect(state.chat).toHaveBeenCalledTimes(1);
    const req = state.chat.mock.calls[0][0];
    expect(req.model).toBe('claude-sonnet-5-5');
    expect(req.tool_choice).toEqual({ type: 'function', function: { name: 'my_tool' } });
    expect(req.max_completion_tokens).toBe(1500);
    expect(req).not.toHaveProperty('temperature');
    expect(req).not.toHaveProperty('top_p');
    expect(Array.isArray(req.tools)).toBe(true);
    expect(req.tools).toHaveLength(1);
    expect(req.tools[0].type).toBe('function');
    expect(req.tools[0].function.name).toBe('my_tool');
    expect(req.tools[0].function.parameters).toEqual(schema);
    const sys = req.messages.find((m: any) => m.role === 'system');
    const usr = req.messages.find((m: any) => m.role === 'user');
    expect(JSON.stringify(sys.content)).toContain('SYSTEM TEXT');
    expect(JSON.stringify(usr.content)).toContain('USER TEXT');
  });

  it('accepts tool arguments given as a JSON string', async () => {
    state.chat.mockResolvedValue(toolResponse('t', { gaps: [{ question: 'q' }] }, true));
    expect(await askForJson('m', 's', 'u', 't', schema)).toEqual({ gaps: [{ question: 'q' }] });
  });

  it('throws when there is no tool call', async () => {
    state.chat.mockResolvedValue({ choices: [{ finish_reason: 'stop', message: { role: 'assistant', content: 'plain text' } }] });
    await expect(askForJson('m', 's', 'u', 't', schema)).rejects.toThrow();
  });

  it('throws when tool_calls is empty', async () => {
    state.chat.mockResolvedValue({ choices: [{ finish_reason: 'stop', message: { role: 'assistant', content: '', tool_calls: [] } }] });
    await expect(askForJson('m', 's', 'u', 't', schema)).rejects.toThrow();
  });

  it('throws when there are no choices', async () => {
    state.chat.mockResolvedValue({ choices: [] });
    await expect(askForJson('m', 's', 'u', 't', schema)).rejects.toThrow();
  });

  it('rejects when chat rejects', async () => {
    state.chat.mockRejectedValue(Object.assign(new Error('boom'), { context: { responseText: 'server said no' } }));
    await expect(askForJson('m', 's', 'u', 't', schema)).rejects.toThrow();
  });
});

describe('readTicket', () => {
  it('reads summary, description, comments and project as the user', async () => {
    addIssue({
      key: 'INT-3',
      summary: 'Rate limit login',
      description: doc(para(text('Limit '), text('attempts', [{ type: 'strong' }]))),
      comments: [adf('first'), adf('second')],
    });
    const t = await readTicket('INT-3');
    expect(t.key).toBe('INT-3');
    expect(t.project).toBe('INT');
    expect(t.summary).toBe('Rate limit login');
    expect(t.description).toBe('Limit attempts');
    expect(t.comments).toHaveLength(2);
    expect(t.comments[0]).toContain('first');
    expect(t.comments[1]).toContain('second');
    expect(state.jiraCalls).toHaveLength(1);
    expect(state.jiraCalls[0].as).toBe('user');
    const path = state.jiraCalls[0].path;
    expect(path.startsWith('/rest/api/3/issue/INT-3')).toBe(true);
    const fields = decodeURIComponent(path.split('fields=')[1] ?? '').split(',');
    for (const f of ['summary', 'description', 'comment', 'project']) expect(fields).toContain(f);
  });

  it('throws on a non-ok response (missing issue)', async () => {
    await expect(readTicket('INT-404')).rejects.toThrow();
  });

  it('throws on a non-ok response (forbidden issue)', async () => {
    addIssue({ key: 'INT-5', readable: false });
    await expect(readTicket('INT-5')).rejects.toThrow();
  });

  it('handles a null description', async () => {
    addIssue({ key: 'INT-6', description: null });
    const t = await readTicket('INT-6');
    expect(t.description).toBe('');
  });

  it('keeps the last 20 comments', async () => {
    addIssue({ key: 'INT-7', comments: Array.from({ length: 25 }, (_, i) => adf(`comment-${String(i + 1).padStart(2, '0')}`)) });
    const t = await readTicket('INT-7');
    expect(t.comments).toHaveLength(20);
    expect(t.comments[0]).toContain('comment-06');
    expect(t.comments[19]).toContain('comment-25');
    expect(t.comments.join('\n')).not.toContain('comment-05');
  });

  it('caps description plus comments at 20,000 characters', async () => {
    addIssue({
      key: 'INT-8',
      description: adf('D'.repeat(15_000)),
      comments: Array.from({ length: 10 }, (_, i) => adf(String(i).repeat(1_000))),
    });
    const t = await readTicket('INT-8');
    const total = t.description.length + t.comments.reduce((n, c) => n + c.length, 0);
    expect(total).toBeLessThanOrEqual(20_000);
    expect(t.description.length).toBeGreaterThan(0);
  });

  it('caps a huge description alone at 20,000 characters', async () => {
    addIssue({ key: 'INT-9', description: adf('x'.repeat(50_000)) });
    const t = await readTicket('INT-9');
    expect(t.description.length).toBeLessThanOrEqual(20_000);
    expect(t.description.length).toBeGreaterThan(0);
  });

  it('leaves text under the cap untouched', async () => {
    addIssue({ key: 'INT-10', description: adf('y'.repeat(19_000)), comments: [adf('short')] });
    const t = await readTicket('INT-10');
    expect(t.description).toBe('y'.repeat(19_000));
    expect(t.comments[0]).toContain('short');
  });
});

describe('listRules (store)', () => {
  it('returns only the requested project (AB vs ABC) and follows the cursor', async () => {
    for (let i = 0; i < 12; i++) putRule(rule({ id: `ab-${String(i).padStart(2, '0')}`, projectKey: 'AB' }));
    for (let i = 0; i < 7; i++) putRule(rule({ id: `abc-${i}`, projectKey: 'ABC' }));
    putRule(rule({ id: 'a-1', projectKey: 'A' }));
    state.kvs.set('spec:AB-1', { issueKey: 'AB-1' });
    state.kvs.set('context:AB', { projectKey: 'AB' });
    const ab = await listRules('AB');
    expect(ab).toHaveLength(12);
    expect(ab.every((r: any) => r.projectKey === 'AB')).toBe(true);
    expect(ab.map((r: any) => r.id).sort()).toEqual(Array.from({ length: 12 }, (_, i) => `ab-${String(i).padStart(2, '0')}`));
    const abc = await listRules('ABC');
    expect(abc).toHaveLength(7);
    expect(abc.every((r: any) => r.projectKey === 'ABC')).toBe(true);
  });

  it('returns an empty list for a project with no rules', async () => {
    putRule(rule({ id: 'x', projectKey: 'ABC' }));
    expect(await listRules('AB')).toEqual([]);
  });

  it('stops at 200 rules', async () => {
    for (let i = 0; i < 230; i++) putRule(rule({ id: `r${String(i).padStart(3, '0')}`, projectKey: 'INT' }));
    const out = await listRules('INT');
    expect(out).toHaveLength(200);
    expect(new Set(out.map((r: any) => r.id)).size).toBe(200);
  });
});
