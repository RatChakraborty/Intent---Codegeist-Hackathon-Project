// SPEC 4.3 buildSpec
import { describe, expect, it } from 'vitest';
import { buildSpec } from '../../src/core/spec';
import { deepFreeze, NOW, rule, ticket } from './fixtures';

const answers = [
  { question: 'Max rows?', answer: '10,000' },
  { question: 'Which delimiter?', answer: 'Comma' },
];

describe('buildSpec', () => {
  it('answer decisions come first with ids a1, a2 and source = ticket key, text "Q: <q> A: <a>"', () => {
    const s = buildSpec(ticket(), answers, [], NOW);
    expect(s.decisions).toEqual([
      { id: 'a1', text: 'Q: Max rows? A: 10,000', source: 'INT-1' },
      { id: 'a2', text: 'Q: Which delimiter? A: Comma', source: 'INT-1' },
    ]);
  });

  it('rule decisions follow answers: id = rule id, text unchanged, source = rule.sourceIssue', () => {
    const r1 = rule({ id: 'rule-x', text: 'Use UTC.', sourceIssue: 'INT-7' });
    const r2 = rule({ id: 'rule-y', text: '  Log errors once.  ', sourceIssue: 'INT-9' });
    const s = buildSpec(ticket(), answers.slice(0, 1), [r1, r2], NOW);
    expect(s.decisions).toEqual([
      { id: 'a1', text: 'Q: Max rows? A: 10,000', source: 'INT-1' },
      { id: 'rule-x', text: 'Use UTC.', source: 'INT-7' },
      { id: 'rule-y', text: '  Log errors once.  ', source: 'INT-9' },
    ]);
  });

  it('rules only: decisions are the rules in order', () => {
    const s = buildSpec(ticket(), [], [rule({ id: 'b' }), rule({ id: 'a' })], NOW);
    expect(s.decisions.map((d) => d.id)).toEqual(['b', 'a']);
  });

  it('issueKey is the ticket key and createdAt equals now', () => {
    const s = buildSpec(ticket({ key: 'ABC-42', project: 'ABC' }), answers, [], '2027-01-02T03:04:05.000Z');
    expect(s.issueKey).toBe('ABC-42');
    expect(s.createdAt).toBe('2027-01-02T03:04:05.000Z');
  });

  it('spec has the title "# <summary> (<key>)", the description, and both headings in order', () => {
    const r = rule({ text: 'Every endpoint checks the caller role.' });
    const s = buildSpec(ticket(), answers, [r], NOW);
    expect(s.spec).toContain('# Add CSV export (INT-1)');
    expect(s.spec).toContain('Users can export the report table as CSV.');
    const iTitle = s.spec.indexOf('# Add CSV export (INT-1)');
    const iDec = s.spec.indexOf('## Decisions');
    const iRules = s.spec.indexOf('## Team rules');
    expect(iTitle).toBeGreaterThanOrEqual(0);
    expect(iDec).toBeGreaterThan(iTitle);
    expect(iRules).toBeGreaterThan(iDec);
    // answer decisions are listed under Decisions, rules under Team rules
    for (const d of ['Q: Max rows? A: 10,000', 'Q: Which delimiter? A: Comma']) {
      const i = s.spec.indexOf(d);
      expect(i).toBeGreaterThan(iDec);
      expect(i).toBeLessThan(iRules);
    }
    expect(s.spec.indexOf('Every endpoint checks the caller role.')).toBeGreaterThan(iRules);
  });

  it('the spec is Markdown whose first line is the title', () => {
    const s = buildSpec(ticket(), answers, [], NOW);
    expect(s.spec.split('\n')[0]).toBe('# Add CSV export (INT-1)');
  });

  it('copies description, answers and rule text byte for byte (Markdown, quotes, emoji, multiple lines)', () => {
    const description = 'Line one with *stars*, _under_ and `code`.\n\n## Not a heading of ours\n- "double" and \'single\' quotes\n<b>html</b> & ampersand \\ backslash\nEmoji: 🚀 ✅ — dash';
    const summary = 'Fix "quoted" `export` 🚀 #1';
    const tricky = [
      { question: 'Use **bold** "quotes"?', answer: 'Yes 👍\nand a second line\n- with a bullet' },
      { question: "What's `x`?", answer: '[link](http://example.com) | pipe' },
    ];
    const r = rule({ text: '> quoted rule with *markdown* and émoji 😀\nsecond line' });
    const s = buildSpec(ticket({ summary, description }), tricky, [r], NOW);
    expect(s.spec).toContain(description);
    expect(s.spec).toContain(`# ${summary} (INT-1)`);
    expect(s.decisions[0].text).toBe('Q: Use **bold** "quotes"? A: Yes 👍\nand a second line\n- with a bullet');
    expect(s.decisions[1].text).toBe("Q: What's `x`? A: [link](http://example.com) | pipe");
    expect(s.decisions[2].text).toBe(r.text);
    expect(s.spec).toContain(s.decisions[0].text);
    expect(s.spec).toContain(s.decisions[1].text);
    expect(s.spec).toContain(r.text);
  });

  it('omits the Decisions heading when there are no answers', () => {
    const s = buildSpec(ticket(), [], [rule()], NOW);
    expect(s.spec).not.toContain('## Decisions');
    expect(s.spec).toContain('## Team rules');
  });

  it('omits the Team rules heading when there are no rules', () => {
    const s = buildSpec(ticket(), answers, [], NOW);
    expect(s.spec).toContain('## Decisions');
    expect(s.spec).not.toContain('## Team rules');
  });

  it('omits both headings when both lists are empty', () => {
    const s = buildSpec(ticket(), [], [], NOW);
    expect(s.spec).not.toContain('## Decisions');
    expect(s.spec).not.toContain('## Team rules');
    expect(s.decisions).toEqual([]);
  });

  it('is deterministic: equal input gives equal output', () => {
    const a = buildSpec(ticket(), answers, [rule()], NOW);
    const b = buildSpec(ticket(), answers, [rule()], NOW);
    expect(a).toEqual(b);
    expect(JSON.stringify(a)).toBe(JSON.stringify(b));
  });

  it('does not mutate its inputs', () => {
    const t = ticket();
    const an = answers.map((a) => ({ ...a }));
    const rs = [rule(), rule({ id: 'r2', text: 'Second' })];
    const before = JSON.stringify([t, an, rs]);
    deepFreeze(t);
    deepFreeze(an);
    deepFreeze(rs);
    expect(() => buildSpec(t, an, rs, NOW)).not.toThrow();
    expect(JSON.stringify([t, an, rs])).toBe(before);
  });

  it('returns exactly the IntentSpec fields', () => {
    const s = buildSpec(ticket(), answers, [rule()], NOW);
    expect(Object.keys(s).sort()).toEqual(['createdAt', 'decisions', 'issueKey', 'spec']);
    for (const d of s.decisions) expect(Object.keys(d).sort()).toEqual(['id', 'source', 'text']);
  });
});
