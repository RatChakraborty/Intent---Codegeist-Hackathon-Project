import { askForJson } from './adapters/llm';
import { readTicket } from './adapters/jira';
import * as store from './adapters/store';
import { findGaps as coreFindGaps } from './core/gaps';
import { buildSpec } from './core/spec';
import { usableRules } from './core/rules';
import { matchesSpec } from './core/results';
import type { Answer, CheckReport, Gap, IntentSpec, Rule } from './core/types';

/** An error whose message is safe and useful to show to the person. */
export class UserError extends Error {}

const ISSUE_KEY = /^[A-Z][A-Z0-9_]+-[0-9]+$/;
const PROJECT_KEY = /^[A-Z][A-Z0-9_]+$/;
const MAX_ANSWERS = 3;
const MAX_ANSWER_LENGTH = 500;
const MAX_SPEC_RULES = 7;

type Req = { payload?: any; context?: any };

function issueKeyOf(req: Req): string {
  const key = req.context?.extension?.issue?.key;
  if (typeof key !== 'string' || !ISSUE_KEY.test(key)) throw new UserError('Open this from a Jira issue.');
  return key;
}

function projectKeyOf(req: Req): string {
  const key = req.context?.extension?.project?.key;
  if (typeof key !== 'string' || !PROJECT_KEY.test(key)) throw new UserError('Open this from a Jira project.');
  return key;
}

function accountIdOf(req: Req): string {
  const id = req.context?.accountId;
  if (typeof id !== 'string' || id === '') throw new UserError('You must be logged in.');
  return id;
}

const isText = (v: unknown, max: number): v is string => typeof v === 'string' && v.trim() !== '' && v.length <= max;

// ---------- Resolvers (issue panel and rules page) ----------

export async function getState(req: Req): Promise<{ spec?: IntentSpec; report?: CheckReport; stale: boolean }> {
  const key = issueKeyOf(req);
  const [spec, report] = await Promise.all([store.getSpec(key), store.getReport(key)]);
  const out: { spec?: IntentSpec; report?: CheckReport; stale: boolean } = {
    stale: !!report && !(spec && matchesSpec(report, spec)),
  };
  if (spec) out.spec = spec;
  if (report) out.report = report;
  return out;
}

export async function findGaps(req: Req): Promise<{ gaps: Gap[]; applied: Rule[] }> {
  const key = issueKeyOf(req);
  const accountId = accountIdOf(req);
  const ticket = await readTicket(key);
  const rules = usableRules(await store.listRules(ticket.project), accountId);
  const started = Date.now();
  const result = await coreFindGaps(ticket, rules, askForJson);
  console.log(`[findGaps] ${Date.now() - started} ms, ${result.gaps.length} gaps, ${result.applied.length} rules`);
  return result;
}

export async function saveSpec(req: Req): Promise<IntentSpec> {
  const key = issueKeyOf(req);
  const accountId = accountIdOf(req);
  const p = req.payload ?? {};
  if (!Array.isArray(p.answers) || p.answers.length > MAX_ANSWERS) {
    throw new UserError(`Give at most ${MAX_ANSWERS} answers.`);
  }
  const answers: Answer[] = p.answers.map((a: any) => {
    if (!a || !isText(a.question, MAX_ANSWER_LENGTH) || !isText(a.answer, MAX_ANSWER_LENGTH)) {
      throw new UserError(`Each question and answer must be non-blank and at most ${MAX_ANSWER_LENGTH} characters.`);
    }
    return { question: a.question.trim(), answer: a.answer.trim() };
  });
  const ruleIds: unknown = p.ruleIds ?? [];
  if (!Array.isArray(ruleIds) || ruleIds.length > 200 || !ruleIds.every((id) => typeof id === 'string')) {
    throw new UserError('Invalid rule list.');
  }
  const ticket = await readTicket(key);
  const wanted = new Set(ruleIds as string[]);
  const rules = usableRules(await store.listRules(ticket.project), accountId)
    .filter((r) => wanted.has(r.id))
    .slice(0, MAX_SPEC_RULES);
  if (answers.length === 0 && rules.length === 0) {
    throw new UserError('Answer at least one question or keep at least one rule to build a spec.');
  }
  const spec = buildSpec(ticket, answers, rules, new Date().toISOString());
  await store.setSpec(spec);
  return spec;
}
