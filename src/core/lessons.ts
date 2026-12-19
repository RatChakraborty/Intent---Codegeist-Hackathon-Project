import type { Rule } from './types';
import { MAX_RULE_LENGTH } from './rules';

/** Lessons from the local monitor become proposed project rules (ADDENDUM-2 4.5). */
export const MAX_LESSONS = 10;
export const MONITOR_OWNER = 'intent-monitor';
const MAX_BODY = 100_000;
const MAX_CATEGORY = 40;
const ISSUE_KEY = /^[A-Z][A-Z0-9_]+-[0-9]+$/;

export type Lesson = { category: string; lesson: string };
type Parsed = { ok: true; issueKey: string; lessons: Lesson[] } | { ok: false; error: string };
const fail = (error: string): Parsed => ({ ok: false, error });

/** True when a web trigger body is a lessons upload rather than a check report. */
export function isLessonsBody(body: string): boolean {
  if (typeof body !== 'string' || body.length > MAX_BODY) return false;
  try {
    const d = JSON.parse(body);
    return !!d && typeof d === 'object' && !Array.isArray(d) && d.kind === 'lessons';
  } catch {
    return false;
  }
}

export function parseLessons(body: string): Parsed {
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
  if (d.kind !== 'lessons') return fail('kind must be "lessons".');
  if (typeof d.issueKey !== 'string' || !ISSUE_KEY.test(d.issueKey)) return fail('issueKey is invalid.');
  if (!Array.isArray(d.lessons) || d.lessons.length === 0) return fail('lessons must be a non-empty list.');
  if (d.lessons.length > MAX_LESSONS) return fail(`At most ${MAX_LESSONS} lessons per request.`);
  const lessons: Lesson[] = [];
  for (const raw of d.lessons) {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return fail('Each lesson must be an object.');
    const l = raw as Record<string, unknown>;
    const text = typeof l.lesson === 'string' ? l.lesson.replace(/\s+/g, ' ').trim() : '';
    if (text === '') continue; // a deny without a lasting lesson proposes nothing
    if (text.length > MAX_RULE_LENGTH) return fail(`A lesson must be at most ${MAX_RULE_LENGTH} characters.`);
    const category = typeof l.category === 'string' ? l.category.trim().slice(0, MAX_CATEGORY) : '';
    lessons.push({ category, lesson: text });
  }
  return { ok: true, issueKey: d.issueKey, lessons };
}

const norm = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

/**
 * New proposed rules for lessons that are not already rules in the project, whatever their
 * status: a rule a person disabled is not proposed again. Duplicates within the batch are dropped.
 */
export function lessonRules(args: {
  existing: Rule[]; lessons: Lesson[]; issueKey: string; now: string; newId: () => string;
}): Rule[] {
  const projectKey = args.issueKey.slice(0, args.issueKey.lastIndexOf('-'));
  const seen = new Set(args.existing.map((r) => norm(r.text)));
  const out: Rule[] = [];
  for (const l of args.lessons) {
    const k = norm(l.lesson);
    if (k === '' || seen.has(k)) continue;
    seen.add(k);
    out.push({
      id: args.newId(),
      projectKey,
      text: l.lesson,
      scope: 'project',
      owner: MONITOR_OWNER,
      status: 'proposed',
      sourceIssue: args.issueKey,
      createdAt: args.now,
      source: 'monitor',
      ...(l.category ? { category: l.category } : {}),
    });
  }
  return out;
}
