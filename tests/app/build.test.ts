// Build report rows and the project total (DECISIONS 39)
import { describe, expect, it } from 'vitest';
import { buildRow, projectCoverage } from '../../src/core/build';
import type { CheckReport, IntentSpec, Verdict } from '../../src/core/types';

const OLD = '2026-12-16T10:00:00.000Z';
const NEW = '2026-12-17T10:00:00.000Z';

const spec = (issueKey: string, createdAt: string, decisions: number): IntentSpec => ({
  issueKey,
  createdAt,
  spec: `# Title (${issueKey})\n`,
  decisions: Array.from({ length: decisions }, (_, i) => ({ id: `a${i + 1}`, text: `D${i + 1}`, source: issueKey })),
});

const report = (issueKey: string, specCreatedAt: string, verdicts: Verdict[]): CheckReport => ({
  issueKey,
  specCreatedAt,
  model: 'm',
  checkedAt: NEW,
  results: verdicts.map((verdict, i) => ({ id: `a${i + 1}`, verdict, evidence: '' })),
});

describe('buildRow check counts', () => {
  it('counts a current check out of every decision in the spec, reported or not', () => {
    const row = buildRow(spec('INT-1', NEW, 3), report('INT-1', NEW, ['followed', 'violated']), undefined, []);
    expect(row.check).toMatchObject({ current: true, followed: 1, violated: 1, total: 3 });
  });

  it('counts an out-of-date check out of the decisions it checked, not the newer spec', () => {
    const row = buildRow(spec('INT-1', NEW, 2), report('INT-1', OLD, ['followed', 'followed', 'followed', 'unsure']), undefined, []);
    expect(row.decisions).toBe(2);
    expect(row.check).toMatchObject({ current: false, followed: 3, total: 4 });
  });

  it('has no check without a report', () => {
    expect(buildRow(spec('INT-1', NEW, 2), undefined, undefined, []).check).toBeNull();
  });
});

describe('projectCoverage', () => {
  it('adds up current checks and leaves out-of-date ones out', () => {
    const rows = [
      buildRow(spec('INT-1', NEW, 2), report('INT-1', NEW, ['followed', 'violated']), undefined, []),
      buildRow(spec('INT-2', NEW, 2), report('INT-2', OLD, ['followed', 'followed', 'followed']), undefined, []),
      buildRow(spec('INT-3', NEW, 5), undefined, undefined, []),
    ];
    expect(projectCoverage(rows)).toEqual({ followed: 1, total: 2, outOfDate: 1 });
  });

  it('is empty for a project without checks', () => {
    expect(projectCoverage([])).toEqual({ followed: 0, total: 0, outOfDate: 0 });
  });
});
