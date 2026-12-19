import type { Answer, Gap, ProjectContext, Rule } from './types';

/**
 * The `intent-trace` issue property: what happened in Jira for one issue, for the local
 * dashboard (DISTILL_DASHBOARD_SPEC.md A.2.6). Version 1. Every part may be null.
 */
export const TRACE_PROPERTY = 'intent-trace';
const MAX_CONTEXT = 2000;
const MAX_PROPERTY = 30_000; // Jira allows 32 KB per property value

export type TraceQuestion = { question: string; options: string[]; why: string; recommended: number };
export type Trace = {
  v: 1;
  issueKey: string;
  updatedAt: string;
  context: { updatedAt: string; source: string; text: string } | null;
  gaps: { at: string; model: string; questions: TraceQuestion[]; appliedRules: { id: string; text: string; source: string }[] } | null;
  spec: {
    createdAt: string;
    answers: { question: string; answer: string; confirmed: boolean }[];
    ruleIds: string[];
    decisions: { id: string; text: string; source: string }[];
  } | null;
  feedback: { at: string; questions: TraceQuestion[] } | null;
};

export type TracePatch = Partial<Pick<Trace, 'context' | 'gaps' | 'spec' | 'feedback'>>;

export function emptyTrace(issueKey: string, now: string): Trace {
  return { v: 1, issueKey, updatedAt: now, context: null, gaps: null, spec: null, feedback: null };
}

/** Reads a stored value; anything that is not a version 1 trace for this issue starts afresh. */
export function readTrace(value: unknown, issueKey: string, now: string): Trace {
  const v = value as Partial<Trace> | null;
  if (!v || typeof v !== 'object' || v.v !== 1 || v.issueKey !== issueKey) return emptyTrace(issueKey, now);
  return { ...emptyTrace(issueKey, now), ...v, v: 1, issueKey };
}

export function mergeTrace(existing: Trace, patch: TracePatch, now: string): Trace {
  const out: Trace = { ...existing, ...patch, updatedAt: now };
  // Keep the property under Jira's size limit: drop the oldest-looking parts first.
  if (JSON.stringify(out).length > MAX_PROPERTY && out.context) out.context = { ...out.context, text: out.context.text.slice(0, 500) };
  if (JSON.stringify(out).length > MAX_PROPERTY) out.feedback = null;
  if (JSON.stringify(out).length > MAX_PROPERTY && out.gaps) out.gaps = { ...out.gaps, appliedRules: [] };
  return out;
}

export const traceQuestions = (gaps: Gap[]): TraceQuestion[] =>
  gaps.map((g) => ({ question: g.question, options: [...g.options], why: g.why, recommended: g.recommended }));

export const traceContext = (c: ProjectContext | null | undefined): Trace['context'] =>
  c ? { updatedAt: c.updatedAt, source: c.source, text: c.text.slice(0, MAX_CONTEXT) } : null;

export const traceRules = (rules: Rule[]) =>
  rules.map((r) => ({ id: r.id, text: r.text, source: r.source ?? (r.owner === 'agent' ? 'agent' : 'person') }));

export const traceAnswers = (answers: Answer[]) =>
  answers.map((a) => ({ question: a.question, answer: a.answer, confirmed: a.confirmed !== false }));
