import type { CheckReport, IntentSpec, Rule } from './types';

/**
 * Build report: what the Monitor did during a build, summarized on the developer's machine and
 * uploaded at Stop (DECISIONS 39). It holds counts and the blocked calls' categories, reasons and
 * safe alternatives. It never holds code or shell commands.
 */
export const OUTCOMES = ['allow', 'deny', 'unchecked', 'skipped', 'error', 'disabled'] as const;
export type Outcome = (typeof OUTCOMES)[number];
const TOOLS = new Set(['Edit', 'Write', 'MultiEdit', 'NotebookEdit', 'Bash']);
const FAILURES = new Set(['timeout', 'unavailable', 'unusable']);
const ISSUE_KEY = /^[A-Z][A-Z0-9_]+-[0-9]+$/;
export const MAX_BLOCKED = 50;
const MAX_BODY = 100_000;

export type BlockedCall = {
  ts: string; tool: string; file: string; outcome: 'deny' | 'unchecked';
  category: string; cwe: string; reason: string; alternative: string; failure: string;
};
export type MonitorSummary = {
  issueKey: string;
  receivedAt: string;
  model: string;
  counts: Record<Outcome, number>;
  p50Seconds: number | null;
  p95Seconds: number | null;
  firstAt: string;
  lastAt: string;
  sessions: number;
  blocked: BlockedCall[];
};

/** Secrets the model may quote in a reason; removed before storing, as the checker also does. */
const SECRET_PATTERNS = [
  /\bsk_(?:live|test)_[A-Za-z0-9]{8,}/g,
  /\bAKIA[0-9A-Z]{16}\b/g,
  /\bgh[pousr]_[A-Za-z0-9]{20,}/g,
  /\bxox[abprs]-[A-Za-z0-9-]{10,}/g,
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/g,
  /\b[A-Za-z0-9+/_-]{40,}={0,2}/g,
];
export function redact(text: string): string {
  let out = text;
  for (const p of SECRET_PATTERNS) out = out.replace(p, '[redacted]');
  return out;
}

export function isMonitorBody(body: string): boolean {
  if (typeof body !== 'string' || body.length > MAX_BODY) return false;
  try {
    const d = JSON.parse(body);
    return !!d && typeof d === 'object' && !Array.isArray(d) && d.kind === 'monitor';
  } catch {
    return false;
  }
}

const str = (v: unknown, max: number) => (typeof v === 'string' ? v.replace(/\s+/g, ' ').trim().slice(0, max) : '');
const count = (v: unknown) => (Number.isInteger(v) && (v as number) >= 0 && (v as number) <= 1_000_000 ? (v as number) : 0);
const seconds = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) && v >= 0 && v < 3600 ? Math.round(v * 100) / 100 : null);

export function parseMonitorBody(
  body: string,
  now: string,
): { ok: true; summary: MonitorSummary } | { ok: false; error: string } {
  let d: any;
  try {
    d = JSON.parse(body);
  } catch {
    return { ok: false, error: 'Body is not valid JSON.' };
  }
  if (!d || typeof d !== 'object' || d.kind !== 'monitor') return { ok: false, error: 'kind must be "monitor".' };
  if (typeof d.issueKey !== 'string' || !ISSUE_KEY.test(d.issueKey)) return { ok: false, error: 'issueKey is invalid.' };
  const s = d.summary;
  if (!s || typeof s !== 'object' || !s.counts || typeof s.counts !== 'object') return { ok: false, error: 'summary.counts is required.' };
  if (!Array.isArray(d.blocked) || d.blocked.length > MAX_BLOCKED) return { ok: false, error: `blocked must be a list of at most ${MAX_BLOCKED}.` };
  const counts = Object.fromEntries(OUTCOMES.map((o) => [o, count(s.counts[o])])) as Record<Outcome, number>;
  const blocked: BlockedCall[] = [];
  for (const b of d.blocked) {
    if (!b || typeof b !== 'object') return { ok: false, error: 'Each blocked call must be an object.' };
    if (!TOOLS.has(b.tool)) return { ok: false, error: 'Unknown tool in a blocked call.' };
    if (b.outcome !== 'deny' && b.outcome !== 'unchecked') return { ok: false, error: 'A blocked call must be deny or unchecked.' };
    blocked.push({
      ts: str(b.ts, 40),
      tool: b.tool,
      file: b.tool === 'Bash' ? '' : str(b.file, 300),
      outcome: b.outcome,
      category: str(b.category, 40),
      cwe: str(b.cwe, 20),
      reason: redact(str(b.reason, 500)),
      alternative: redact(str(b.alternative, 800)),
      failure: FAILURES.has(b.failure) ? b.failure : '',
    });
  }
  return {
    ok: true,
    summary: {
      issueKey: d.issueKey,
      receivedAt: now,
      model: str(s.model, 80),
      counts,
      p50Seconds: seconds(s.p50Seconds),
      p95Seconds: seconds(s.p95Seconds),
      firstAt: str(s.firstAt, 40),
      lastAt: str(s.lastAt, 40),
      sessions: count(s.sessions),
      blocked,
    },
  };
}

/** One issue's build, as the panel's Build report and the project dashboard show it. */
export type BuildRow = {
  issueKey: string;
  title: string;
  specCreatedAt: string;
  decisions: number;
  unconfirmed: number;
  /** total is how many decisions the counts are out of: the spec's when current, else the older report's. */
  check: {
    checkedAt: string; model: string; followed: number; violated: number; unsure: number; total: number; current: boolean;
  } | null;
  monitor: { stopped: number; wentThrough: number; quickPassed: number; lastAt: string } | null;
  lessonRules: { proposed: number; approved: number; disabled: number };
};

/** The ticket title from the spec Markdown's first line: "# <summary> (<KEY>)". */
export function specTitle(spec: IntentSpec): string {
  const first = spec.spec.split('\n', 1)[0] ?? '';
  const m = first.match(/^#\s+(.*?)\s+\([A-Z][A-Z0-9_]+-\d+\)\s*$/);
  return m ? m[1] : first.replace(/^#\s+/, '');
}

export function buildRow(spec: IntentSpec, report: CheckReport | undefined, monitor: MonitorSummary | undefined, rules: Rule[]): BuildRow {
  const current = !!report && report.issueKey === spec.issueKey && report.specCreatedAt === spec.createdAt;
  const mine = rules.filter((r) => r.source === 'monitor' && r.sourceIssue === spec.issueKey);
  const tally = (v: string) => (report ? report.results.filter((r) => r.verdict === v).length : 0);
  return {
    issueKey: spec.issueKey,
    title: specTitle(spec),
    specCreatedAt: spec.createdAt,
    decisions: spec.decisions.length,
    unconfirmed: spec.decisions.filter((d) => d.text.endsWith('(default, not confirmed)')).length,
    check: report
      ? {
          checkedAt: report.checkedAt,
          model: report.model,
          followed: tally('followed'),
          violated: tally('violated'),
          unsure: tally('unsure'),
          total: current ? spec.decisions.length : report.results.length,
          current,
        }
      : null,
    monitor: monitor
      ? {
          stopped: monitor.counts.deny + monitor.counts.unchecked,
          wentThrough: monitor.counts.allow,
          quickPassed: monitor.counts.skipped,
          lastAt: monitor.lastAt,
        }
      : null,
    lessonRules: {
      proposed: mine.filter((r) => r.status === 'proposed').length,
      approved: mine.filter((r) => r.status === 'approved').length,
      disabled: mine.filter((r) => r.status === 'disabled').length,
    },
  };
}

/** Decisions followed across the project, from checks that match the issue's current spec. */
export function projectCoverage(rows: BuildRow[]): { followed: number; total: number; outOfDate: number } {
  const checks = rows.flatMap((r) => (r.check ? [r.check] : []));
  const current = checks.filter((c) => c.current);
  return {
    followed: current.reduce((n, c) => n + c.followed, 0),
    total: current.reduce((n, c) => n + c.total, 0),
    outOfDate: checks.length - current.length,
  };
}
