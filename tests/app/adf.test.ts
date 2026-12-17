// SPEC 4.3 flattenAdf
import { describe, expect, it } from 'vitest';
import { flattenAdf } from '../../src/adapters/jira';
import { doc, para, text } from './fixtures';

describe('flattenAdf', () => {
  it('null gives an empty string', () => {
    expect(flattenAdf(null)).toBe('');
  });

  it('undefined gives an empty string', () => {
    expect(flattenAdf(undefined)).toBe('');
  });

  it('joins marked text runs in one paragraph with nothing between them', () => {
    const d = doc(para(text('Hello '), text('bold', [{ type: 'strong' }]), text(' and '), text('code', [{ type: 'code' }]), text('!', [{ type: 'em' }])));
    expect(flattenAdf(d)).toBe('Hello bold and code!');
  });

  it('separates two paragraphs with a newline', () => {
    const out = flattenAdf(doc(para(text('First.')), para(text('Second.'))));
    expect(out).toMatch(/^First\.\n+Second\.$/);
  });

  it('a heading is a block whose text runs join', () => {
    const out = flattenAdf(doc({ type: 'heading', attrs: { level: 2 }, content: [text('Big '), text('title')] }, para(text('Body'))));
    expect(out).toMatch(/^Big title\n+Body$/);
  });

  it('nested bullet lists keep every item on its own line', () => {
    const li = (...c: any[]) => ({ type: 'listItem', content: c });
    const ul = (...c: any[]) => ({ type: 'bulletList', content: c });
    const d = doc(ul(li(para(text('one'))), li(para(text('two')), ul(li(para(text('two-a'))), li(para(text('two-b')))))));
    const out = flattenAdf(d);
    const lines = out.split('\n').map((l) => l.trim()).filter(Boolean);
    expect(lines.map((l) => l.replace(/^[-*•]\s*/, ''))).toEqual(['one', 'two', 'two-a', 'two-b']);
  });

  it('a code block keeps its text including inner newlines', () => {
    const d = doc(para(text('Before')), { type: 'codeBlock', attrs: { language: 'ts' }, content: [text('const a = 1;\nconst b = 2;')] }, para(text('After')));
    const out = flattenAdf(d);
    expect(out).toContain('const a = 1;\nconst b = 2;');
    expect(out.indexOf('Before')).toBeLessThan(out.indexOf('const a'));
    expect(out.indexOf('const b = 2;')).toBeLessThan(out.indexOf('After'));
    expect(out).not.toContain('Beforeconst');
    expect(out).not.toContain('2;After');
  });

  it('hardBreak is a newline', () => {
    expect(flattenAdf(doc(para(text('line1'), { type: 'hardBreak' }, text('line2'))))).toBe('line1\nline2');
  });

  it('unknown nodes contribute their children', () => {
    const d = doc(para(text('a'), { type: 'mysteryInline', content: [text('b'), text('c')] }, text('d')));
    expect(flattenAdf(d)).toBe('abcd');
  });

  it('an unknown block wrapper still yields its paragraphs', () => {
    const d = doc({ type: 'panel', attrs: { panelType: 'info' }, content: [para(text('inside'))] });
    expect(flattenAdf(d).trim()).toBe('inside');
  });

  it('leaves no leading or trailing junk for a single paragraph', () => {
    expect(flattenAdf(doc(para(text('only'))))).toBe('only');
  });
});
