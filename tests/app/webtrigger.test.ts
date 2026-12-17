// SPEC 5.4 web trigger
import { beforeEach, describe, expect, it } from 'vitest';
import { checkResultsTrigger } from '../../src/index';
import { snapshotKvs, state } from './mocks/state';
import { putSpec } from './fixtures';

const TOKEN = 'tok_9f8e7d6c5b4a39281706f5e4d3c2b1a0ffeeddccbbaa99887766554433221100';
const MARK = 'BODY-MARKER-7731';

const spec = {
  issueKey: 'INT-7',
  createdAt: '2026-12-16T10:00:00.000Z',
  spec: '# s',
  decisions: [
    { id: 'a1', text: 'Q: a A: b', source: 'INT-7' },
    { id: 'r1', text: 'rule', source: 'INT-1' },
  ],
};
const report = (over: any = {}) => ({
  issueKey: 'INT-7',
  specCreatedAt: spec.createdAt,
  model: 'qwen3.5:4b',
  checkedAt: '2026-12-16T11:00:00.000Z',
  results: [
    { id: 'a1', verdict: 'violated', evidence: `+ limit = 11 ${MARK}` },
    { id: 'r1', verdict: 'followed', evidence: '' },
  ],
  ...over,
});

const req = (opts: { method?: string; headers?: Record<string, string[]>; body?: string } = {}) => ({
  method: opts.method ?? 'POST',
  headers: opts.headers ?? { 'x-intent-token': [TOKEN], 'content-type': ['application/json'] },
  body: opts.body ?? JSON.stringify(report()),
});

async function send(r: any) {
  const res: any = await checkResultsTrigger(r as any);
  expect(res).toBeTypeOf('object');
  expect(typeof res.statusCode).toBe('number');
  expect(typeof res.body).toBe('string');
  JSON.parse(res.body); // body is JSON
  return res;
}

function noLeak(res: any) {
  const s = JSON.stringify(res);
  expect(s).not.toContain(TOKEN);
  expect(s).not.toContain(MARK);
}

beforeEach(() => {
  process.env.INTENT_TOKEN = TOKEN;
  putSpec(spec);
});

describe('checkResultsTrigger', () => {
  it('stores a valid report: 200 {"ok":true}', async () => {
    const res = await send(req());
    expect(res.statusCode).toBe(200);
    expect(JSON.parse(res.body)).toEqual({ ok: true });
    expect(state.kvs.get('report:INT-7')).toEqual(report());
    noLeak(res);
  });

  it('stores the parsed report (extra fields removed, evidence cut to 500)', async () => {
    const r: any = report();
    r.extra = 'x';
    r.results[1].evidence = 'e'.repeat(900);
    const res = await send(req({ body: JSON.stringify(r) }));
    expect(res.statusCode).toBe(200);
    const stored = state.kvs.get('report:INT-7');
    expect(stored).not.toHaveProperty('extra');
    expect(stored.results[1].evidence).toHaveLength(500);
  });

  it.each(['GET', 'PUT', 'DELETE', 'get', 'OPTIONS'])('method %s gives 405', async (method) => {
    const res = await send(req({ method }));
    expect(res.statusCode).toBe(405);
  });

  it('method check comes first: GET with a bad token gives 405', async () => {
    const res = await send(req({ method: 'GET', headers: { 'x-intent-token': ['wrong'] }, body: 'garbage' }));
    expect(res.statusCode).toBe(405);
  });

  it('missing header gives 401', async () => {
    const res = await send(req({ headers: { 'content-type': ['application/json'] } }));
    expect(res.statusCode).toBe(401);
  });

  it('wrong token of equal length gives 401', async () => {
    const wrong = TOKEN.slice(0, -1) + (TOKEN.endsWith('0') ? '1' : '0');
    const res = await send(req({ headers: { 'x-intent-token': [wrong] } }));
    expect(res.statusCode).toBe(401);
    noLeak(res);
  });

  it.each([['shorter', 'abc'], ['longer', TOKEN + 'x'], ['empty', ''], ['multibyte', 'é'.repeat(TOKEN.length / 2)]])(
    'token of different length (%s) gives 401 without throwing',
    async (_n, tok) => {
      const res = await send(req({ headers: { 'x-intent-token': [tok] } }));
      expect(res.statusCode).toBe(401);
      noLeak(res);
    },
  );

  it('a bad token with a bad body gives 401 (auth before parsing)', async () => {
    const res = await send(req({ headers: { 'x-intent-token': ['nope'] }, body: `{not json ${MARK}` }));
    expect(res.statusCode).toBe(401);
    noLeak(res);
  });

  it.each(['X-Intent-Token', 'X-INTENT-TOKEN', 'x-Intent-token'])('header name %s is accepted (any letter case)', async (name) => {
    const res = await send(req({ headers: { [name]: [TOKEN] } }));
    expect(res.statusCode).toBe(200);
  });

  it('unset INTENT_TOKEN rejects the empty header', async () => {
    delete process.env.INTENT_TOKEN;
    const res = await send(req({ headers: { 'x-intent-token': [''] } }));
    expect(res.statusCode).toBe(401);
  });

  it('unset INTENT_TOKEN rejects a missing header', async () => {
    delete process.env.INTENT_TOKEN;
    const res = await send(req({ headers: {} }));
    expect(res.statusCode).toBe(401);
  });

  it('empty INTENT_TOKEN rejects the empty header', async () => {
    process.env.INTENT_TOKEN = '';
    const res = await send(req({ headers: { 'x-intent-token': [''] } }));
    expect(res.statusCode).toBe(401);
  });

  it('unset INTENT_TOKEN rejects any token value', async () => {
    delete process.env.INTENT_TOKEN;
    const res = await send(req({ headers: { 'x-intent-token': ['undefined'] } }));
    expect(res.statusCode).toBe(401);
  });

  it('invalid JSON body gives 400 and does not echo it', async () => {
    const res = await send(req({ body: `{"issueKey": "INT-7", ${MARK}` }));
    expect(res.statusCode).toBe(400);
    noLeak(res);
  });

  it('a report failing the contract gives 400 and does not echo it', async () => {
    const res = await send(req({ body: JSON.stringify(report({ issueKey: 'int-7', model: MARK })) }));
    expect(res.statusCode).toBe(400);
    noLeak(res);
  });

  it('no stored spec gives 404', async () => {
    const res = await send(req({ body: JSON.stringify(report({ issueKey: 'INT-8' })) }));
    expect(res.statusCode).toBe(404);
    noLeak(res);
  });

  it('a report for another spec version gives 409', async () => {
    const res = await send(req({ body: JSON.stringify(report({ specCreatedAt: '2026-12-15T00:00:00.000Z' })) }));
    expect(res.statusCode).toBe(409);
    noLeak(res);
  });

  it('a report with an unknown decision id gives 409', async () => {
    const r = report();
    r.results.push({ id: 'zz', verdict: 'followed', evidence: '' });
    const res = await send(req({ body: JSON.stringify(r) }));
    expect(res.statusCode).toBe(409);
  });

  it('a partial report still stores', async () => {
    const r = report();
    r.results = [r.results[1]];
    const res = await send(req({ body: JSON.stringify(r) }));
    expect(res.statusCode).toBe(200);
  });

  it('a token header with several values does not throw', async () => {
    const res = await send(req({ headers: { 'x-intent-token': ['wrong', TOKEN] } }));
    expect([200, 401]).toContain(res.statusCode);
  });

  it('every failed request writes nothing', async () => {
    const cases = [
      req({ method: 'GET' }),
      req({ headers: {} }),
      req({ headers: { 'x-intent-token': ['bad'] } }),
      req({ body: 'not json' }),
      req({ body: JSON.stringify(report({ issueKey: 'INT-8' })) }),
      req({ body: JSON.stringify(report({ specCreatedAt: 'other' })) }),
    ];
    const before = snapshotKvs();
    for (const c of cases) {
      const res = await send(c);
      expect(res.statusCode).not.toBe(200);
    }
    expect(snapshotKvs()).toEqual(before);
    expect(state.kvsWrites).toEqual([]);
  });

  it('missing body gives 400 with a valid token', async () => {
    const res = await send({ method: 'POST', headers: { 'x-intent-token': [TOKEN] } });
    expect(res.statusCode).toBe(400);
  });
});
