import type { CheckReport, CheckResult, IntentSpec, Verdict } from './types';

const MAX_BODY = 100_000;
const MAX_EVIDENCE = 500;
const ISSUE_KEY = /^[A-Z][A-Z0-9_]+-[0-9]+$/;
const VERDICTS: Verdict[] = ['followed', 'violated', 'unsure'];

type Parsed = { ok: true; report: CheckReport } | { ok: false; error: string };
const fail = (error: string): Parsed => ({ ok: false, error });
const nonEmpty = (v: unknown): v is string => typeof v === 'string' && v.length > 0;

export function parseCheckReport(body: string): Parsed {
  if (typeof body !== 'string') return fail('Body must be a string.');
  if (body.length > MAX_BODY) return fail('Body is too large.');
  let data: unknown;
  try {
    data = JSON.parse(body);
  } catch {
    return fail('Body is not valid JSON.');
  }
  if (!data || typeof data !== 'object' || Array.isArray(data)) return fail('Body must be a JSON object.');
  const d = data as Record<string, unknown>;
  if (typeof d.issueKey !== 'string' || !ISSUE_KEY.test(d.issueKey)) return fail('issueKey is invalid.');
  if (!nonEmpty(d.specCreatedAt)) return fail('specCreatedAt is required.');
  if (!nonEmpty(d.model)) return fail('model is required.');
  if (!nonEmpty(d.checkedAt)) return fail('checkedAt is required.');
  if (!Array.isArray(d.results) || d.results.length < 1 || d.results.length > 20) {
    return fail('results must have 1 to 20 items.');
  }
  const ids = new Set<string>();
  const results: CheckResult[] = [];
  for (const item of d.results) {
    if (!item || typeof item !== 'object' || Array.isArray(item)) return fail('Each result must be an object.');
    const r = item as Record<string, unknown>;
    if (!nonEmpty(r.id)) return fail('Each result needs an id.');
    if (ids.has(r.id)) return fail('Result ids must be unique.');
    ids.add(r.id);
    if (typeof r.verdict !== 'string' || !VERDICTS.includes(r.verdict as Verdict)) return fail('Invalid verdict.');
    if (typeof r.evidence !== 'string') return fail('evidence must be a string.');
    results.push({ id: r.id, verdict: r.verdict as Verdict, evidence: r.evidence.slice(0, MAX_EVIDENCE) });
  }
  return {
    ok: true,
    report: {
      issueKey: d.issueKey,
      specCreatedAt: d.specCreatedAt,
      model: d.model,
      checkedAt: d.checkedAt,
      results,
    },
  };
}

export function matchesSpec(report: CheckReport, spec: IntentSpec): boolean {
  if (report.issueKey !== spec.issueKey) return false;
  if (report.specCreatedAt !== spec.createdAt) return false;
  const ids = new Set(spec.decisions.map((d) => d.id));
  return report.results.every((r) => ids.has(r.id));
}
