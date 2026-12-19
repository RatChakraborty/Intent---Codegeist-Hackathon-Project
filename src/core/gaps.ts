import type { AskJson, Gap, Rule, Ticket } from './types';
import { GAPS_PROMPT, GAPS_SCHEMA, GAPS_TOOL } from '../prompts/gaps';

export const GAPS_MODEL = 'claude-sonnet-5-5';
const MAX_GAPS = 3;
const MAX_OPTIONS = 3;

const norm = (s: string) => s.toLowerCase().replace(/\s+/g, '');

export function cleanGap(raw: unknown): Gap | null {
  if (!raw || typeof raw !== 'object') return null;
  const g = raw as Record<string, unknown>;
  if (typeof g.question !== 'string' || g.question.trim() === '') return null;
  if (!Array.isArray(g.options)) return null;
  const seen = new Map<string, number>();
  const options: string[] = [];
  const newIndex: number[] = []; // raw option index -> index in options, or -1
  for (const o of g.options) {
    if (typeof o !== 'string' || o.trim() === '') {
      newIndex.push(-1);
      continue;
    }
    const k = norm(o);
    const known = seen.get(k);
    if (known !== undefined) {
      newIndex.push(known); // a duplicate points at the option it repeats
      continue;
    }
    seen.set(k, options.length);
    newIndex.push(options.length);
    options.push(o.trim());
  }
  if (options.length < 2) return null;
  const kept = options.slice(0, MAX_OPTIONS);
  const r = g.recommended;
  const mapped = typeof r === 'number' && Number.isInteger(r) && r >= 0 && r < newIndex.length ? newIndex[r] : -1;
  return {
    question: g.question.trim(),
    options: kept,
    why: typeof g.why === 'string' ? g.why.trim() : '',
    recommended: mapped >= 0 && mapped < kept.length ? mapped : 0,
  };
}

export async function findGaps(
  ticket: Ticket,
  rules: Rule[],
  ask: AskJson,
  projectContext?: string,
): Promise<{ gaps: Gap[]; applied: Rule[] }> {
  const input: Record<string, unknown> = {
    ticket,
    rules: rules.map((r) => ({ id: r.id, text: r.text })),
  };
  if (typeof projectContext === 'string' && projectContext.trim() !== '') {
    input.projectContext = projectContext;
  }
  const out = await ask(GAPS_MODEL, GAPS_PROMPT, JSON.stringify(input), GAPS_TOOL, GAPS_SCHEMA);
  const o = out && typeof out === 'object' ? (out as Record<string, unknown>) : {};

  const gaps: Gap[] = [];
  const asked = new Set<string>();
  for (const raw of Array.isArray(o.gaps) ? o.gaps : []) {
    if (gaps.length >= MAX_GAPS) break;
    const gap = cleanGap(raw);
    if (!gap) continue;
    const k = norm(gap.question);
    if (asked.has(k)) continue;
    asked.add(k);
    gaps.push(gap);
  }

  const ids = new Set(
    (Array.isArray(o.appliedRuleIds) ? o.appliedRuleIds : []).filter((x): x is string => typeof x === 'string'),
  );
  const applied = rules.filter((r) => ids.has(r.id));
  return { gaps, applied };
}
