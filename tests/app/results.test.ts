// SPEC 4.3 parseCheckReport and matchesSpec
import { describe, expect, it } from 'vitest';
import { matchesSpec, parseCheckReport } from '../../src/core/results';

const baseline = () => ({
  issueKey: 'INT-12',
  specCreatedAt: '2026-12-16T10:00:00.000Z',
  model: 'qwen3.5:4b',
  checkedAt: '2026-12-16T11:00:00.000Z',
  results: [
    { id: 'a1', verdict: 'followed', evidence: '+  limit = 10' },
    { id: 'r-uuid', verdict: 'violated', evidence: 'retries = 5' },
    { id: 'a2', verdict: 'unsure', evidence: '' },
  ],
});

const reject = (body: string) => {
  const r = parseCheckReport(body);
  expect(r.ok).toBe(false);
  if (!r.ok) {
    expect(typeof r.error).toBe('string');
    expect(r.error.length).toBeGreaterThan(0);
  }
};
const with_ = (patch: (o: any) => void) => {
  const o: any = baseline();
  patch(o);
  return JSON.stringify(o);
};

describe('parseCheckReport', () => {
  it('accepts the baseline report unchanged', () => {
    const r = parseCheckReport(JSON.stringify(baseline()));
    expect(r.ok).toBe(true);
    if (r.ok) expect(r.report).toEqual(baseline());
  });

  it.each(['INT-1', 'AB-0', 'A1-99', 'MY_PROJ-12345'])('accepts issue key %s', (k) => {
    expect(parseCheckReport(with_((o) => (o.issueKey = k))).ok).toBe(true);
  });

  // bullet 1: at most 100,000 characters of valid JSON with an object at the top
  it('rejects non-JSON', () => reject('not json {'));
  it('rejects an empty body', () => reject(''));
  it('rejects a top-level array', () => reject(JSON.stringify([baseline()])));
  it.each([['null'], ['"string"'], ['42'], ['true']])('rejects top-level %s', (b) => reject(b));
  it('rejects a body over 100,000 characters', () => {
    const o: any = baseline();
    o.pad = 'x'.repeat(100_001);
    reject(JSON.stringify(o));
  });
  it('accepts a body of exactly 100,000 characters', () => {
    const o: any = baseline();
    o.pad = '';
    const len = JSON.stringify(o).length;
    o.pad = 'x'.repeat(100_000 - len);
    const body = JSON.stringify(o);
    expect(body.length).toBe(100_000);
    expect(parseCheckReport(body).ok).toBe(true);
  });

  // bullet 2: issueKey pattern
  it.each([
    ['lowercase', 'int-12'],
    ['mixed case', 'Int-12'],
    ['single letter project', 'I-12'],
    ['no number', 'INT-'],
    ['no dash', 'INT12'],
    ['leading digit', '1NT-12'],
    ['trailing text', 'INT-12x'],
    ['spaces', ' INT-12'],
    ['newline suffix', 'INT-12\n'],
    ['empty', ''],
    ['number type', 12],
    ['missing', undefined],
  ])('rejects issueKey (%s)', (_n, k) => reject(with_((o) => (k === undefined ? delete o.issueKey : (o.issueKey = k)))));

  // bullet 3: non-empty strings
  for (const f of ['specCreatedAt', 'model', 'checkedAt']) {
    it.each([
      ['empty', ''],
      ['number', 1],
      ['null', null],
      ['missing', undefined],
    ])(`rejects ${f} (%s)`, (_n, v) => reject(with_((o) => (v === undefined ? delete o[f] : (o[f] = v)))));
  }

  // bullet 4: results
  it('rejects empty results', () => reject(with_((o) => (o.results = []))));
  it('rejects missing results', () => reject(with_((o) => delete o.results)));
  it('rejects results that is not an array', () => reject(with_((o) => (o.results = { id: 'a1', verdict: 'followed', evidence: '' }))));
  it('accepts 20 results', () => {
    const body = with_((o) => (o.results = Array.from({ length: 20 }, (_, i) => ({ id: `d${i}`, verdict: 'unsure', evidence: '' }))));
    expect(parseCheckReport(body).ok).toBe(true);
  });
  it('rejects 21 results', () =>
    reject(with_((o) => (o.results = Array.from({ length: 21 }, (_, i) => ({ id: `d${i}`, verdict: 'unsure', evidence: '' }))))));
  it('rejects duplicate ids', () => reject(with_((o) => (o.results[1].id = 'a1'))));
  it('rejects an empty id', () => reject(with_((o) => (o.results[0].id = ''))));
  it('rejects a non-string id', () => reject(with_((o) => (o.results[0].id = 1))));
  it('rejects a missing id', () => reject(with_((o) => delete o.results[0].id)));
  it.each([['VIOLATED'], ['passed'], [''], [null]])('rejects verdict %j', (v) => reject(with_((o) => (o.results[0].verdict = v))));
  it('rejects a missing verdict', () => reject(with_((o) => delete o.results[0].verdict)));
  it.each([[null], [5], [['x']]])('rejects evidence %j', (v) => reject(with_((o) => (o.results[0].evidence = v))));
  it('rejects missing evidence', () => reject(with_((o) => delete o.results[0].evidence)));
  it('rejects a result that is not an object', () => reject(with_((o) => (o.results[0] = 'a1'))));

  it('removes extra fields at the top level and in results', () => {
    const body = with_((o) => {
      o.extra = 'x';
      o.__proto_like = { polluted: true };
      o.results[0].extra = 'y';
      o.results[0].score = 1;
    });
    const r = parseCheckReport(body);
    expect(r.ok).toBe(true);
    if (r.ok) {
      expect(Object.keys(r.report).sort()).toEqual(['checkedAt', 'issueKey', 'model', 'results', 'specCreatedAt']);
      for (const x of r.report.results) expect(Object.keys(x).sort()).toEqual(['evidence', 'id', 'verdict']);
      expect(r.report).toEqual(baseline());
    }
  });

  it('cuts evidence to 500 characters', () => {
    const long = 'e'.repeat(800);
    const r = parseCheckReport(with_((o) => (o.results[0].evidence = long)));
    expect(r.ok).toBe(true);
    if (r.ok) expect(r.report.results[0].evidence).toBe(long.slice(0, 500));
  });

  it('keeps evidence of exactly 500 characters', () => {
    const e = 'f'.repeat(500);
    const r = parseCheckReport(with_((o) => (o.results[0].evidence = e)));
    expect(r.ok && r.report.results[0].evidence).toBe(e);
  });
});

describe('matchesSpec', () => {
  const spec = {
    issueKey: 'INT-12',
    createdAt: '2026-12-16T10:00:00.000Z',
    spec: '# x',
    decisions: [
      { id: 'a1', text: 'Q: a A: b', source: 'INT-12' },
      { id: 'a2', text: 'Q: c A: d', source: 'INT-12' },
      { id: 'r-uuid', text: 'Use UTC', source: 'INT-3' },
    ],
  };

  it('is true for a matching report', () => {
    expect(matchesSpec(baseline() as any, spec)).toBe(true);
  });
  it('is false for a different issue key', () => {
    expect(matchesSpec({ ...baseline(), issueKey: 'INT-13' } as any, spec)).toBe(false);
  });
  it('is false for a different specCreatedAt', () => {
    expect(matchesSpec({ ...baseline(), specCreatedAt: '2026-12-16T10:00:00.001Z' } as any, spec)).toBe(false);
  });
  it('is false when a result id is not a decision id', () => {
    const r: any = baseline();
    r.results.push({ id: 'a9', verdict: 'followed', evidence: '' });
    expect(matchesSpec(r, spec)).toBe(false);
  });
  it('a report covering only some decisions still matches', () => {
    const r: any = baseline();
    r.results = [r.results[0]];
    expect(matchesSpec(r, spec)).toBe(true);
  });
});
