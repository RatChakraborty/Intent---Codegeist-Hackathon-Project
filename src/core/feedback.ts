import type { AskJson, CheckReport, Gap, IntentSpec, Rule } from './types';
import { cleanGap, GAPS_MODEL } from './gaps';
import { FEEDBACK_PROMPT, FEEDBACK_SCHEMA, FEEDBACK_TOOL } from '../prompts/feedback';

const MAX_QUESTIONS = 3;

/** True when the check found something worth asking about (ADDENDUM-2 3.3). */
export function needsFeedback(report: CheckReport, monitorRules: Rule[]): boolean {
  return report.results.some((r) => r.verdict !== 'followed') || monitorRules.length > 0;
}

/**
 * Up to three feedback questions after a check. Returns [] without a model call when every decision
 * was followed and the monitor blocked nothing.
 */
export async function feedbackQuestions(
  spec: IntentSpec,
  report: CheckReport,
  monitorRules: Rule[],
  ask: AskJson,
): Promise<Gap[]> {
  if (!needsFeedback(report, monitorRules)) return [];
  const texts = new Map(spec.decisions.map((d) => [d.id, d.text]));
  const input = {
    issueKey: spec.issueKey,
    results: report.results.map((r) => ({ decision: texts.get(r.id) ?? r.id, verdict: r.verdict, evidence: r.evidence })),
    monitorBlocked: monitorRules.map((r) => ({ category: r.category ?? '', lesson: r.text })),
  };
  const out = await ask(GAPS_MODEL, FEEDBACK_PROMPT, JSON.stringify(input), FEEDBACK_TOOL, FEEDBACK_SCHEMA);
  const raw = out && typeof out === 'object' && Array.isArray((out as any).questions) ? (out as any).questions : [];
  const questions: Gap[] = [];
  const seen = new Set<string>();
  for (const q of raw) {
    if (questions.length >= MAX_QUESTIONS) break;
    const g = cleanGap(q);
    if (!g) continue;
    const k = g.question.toLowerCase().replace(/\s+/g, '');
    if (seen.has(k)) continue;
    seen.add(k);
    questions.push(g);
  }
  return questions;
}
