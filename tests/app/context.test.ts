// ADDENDUM A.1 / C.1 newContext
import { describe, expect, it } from 'vitest';
import { newContext } from '../../src/core/context';
import { NOW } from './fixtures';

const base = { projectKey: 'INT', updatedBy: 'acc-alice', source: 'person' as const, now: NOW };

describe('newContext', () => {
  it('returns a ProjectContext with the given fields', () => {
    expect(newContext({ ...base, text: 'Express app.' })).toEqual({
      projectKey: 'INT',
      text: 'Express app.',
      updatedAt: NOW,
      updatedBy: 'acc-alice',
      source: 'person',
    });
  });

  it('keeps source agent', () => {
    expect(newContext({ ...base, source: 'agent', text: 'x' }).source).toBe('agent');
  });

  it('accepts 1 character', () => {
    expect(newContext({ ...base, text: 'x' }).text).toBe('x');
  });

  it('accepts 8,000 characters', () => {
    const t = 'c'.repeat(8000);
    expect(newContext({ ...base, text: t }).text).toBe(t);
  });

  it('throws at 8,001 characters', () => {
    expect(() => newContext({ ...base, text: 'c'.repeat(8001) })).toThrow();
  });

  it.each([[''], ['   '], ['\n\t\n']])('throws on blank text %j', (t) => {
    expect(() => newContext({ ...base, text: t })).toThrow();
  });

  it('trims, and the limit applies after trimming', () => {
    expect(newContext({ ...base, text: '\n  Stack: Go.  \n' }).text).toBe('Stack: Go.');
    const t = 'd'.repeat(8000);
    expect(newContext({ ...base, text: `  ${t}\n` }).text).toBe(t);
  });

  it('keeps inner newlines', () => {
    expect(newContext({ ...base, text: 'a\nb\n\nc' }).text).toBe('a\nb\n\nc');
  });
});
