import { randomUUID, timingSafeEqual } from 'crypto';
import { askForJson } from './adapters/llm';
import { readTicket } from './adapters/jira';
import * as store from './adapters/store';
import { findGaps as coreFindGaps } from './core/gaps';
import { buildSpec } from './core/spec';
import { decideRule, MAX_RULE_LENGTH, newRule, usableRules } from './core/rules';
import { matchesSpec, parseCheckReport } from './core/results';
import type { Answer, CheckReport, Gap, IntentSpec, Rule, Ticket } from './core/types';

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

// ---------- Rules proposed from the panel or an agent ----------

async function propose(
  ticket: Ticket,
  text: string,
  owner: string | undefined,
): Promise<{ proposed: boolean; rule?: Rule }> {
  const decision = await decideRule(ticket, text, askForJson);
  if (!decision.isRule) return { proposed: false };
  const rule = newRule({
    ticket,
    text,
    scope: owner ? decision.scope : 'project',
    owner: owner ?? 'agent',
    id: randomUUID(),
    now: new Date().toISOString(),
  });
  await store.saveRule(rule);
  return { proposed: true, rule };
}

export async function proposeRule(req: Req): Promise<{ proposed: boolean; rule?: Rule }> {
  const key = issueKeyOf(req);
  const accountId = accountIdOf(req);
  const text = req.payload?.text;
  if (!isText(text, MAX_RULE_LENGTH) || text.trim().length > MAX_RULE_LENGTH) {
    throw new UserError(`A rule must be non-blank and at most ${MAX_RULE_LENGTH} characters.`);
  }
  const ticket = await readTicket(key);
  return propose(ticket, text.trim(), accountId);
}

// ---------- Rovo actions (MCP tools) ----------

const NO_ISSUE = 'Issue not found or you do not have permission to see it.';

export async function getSpecAction(payload: any): Promise<IntentSpec | { error: string }> {
  const key = payload?.issueKey;
  if (typeof key !== 'string' || !ISSUE_KEY.test(key)) return { error: 'issueKey must look like INT-1.' };
  try {
    await readTicket(key);
  } catch {
    return { error: NO_ISSUE };
  }
  const spec = await store.getSpec(key);
  if (!spec) return { error: `No Intent spec has been saved for ${key}. Build one in the Intent panel on the issue.` };
  return spec;
}

export async function proposeRuleAction(payload: any): Promise<{ proposed: boolean; rule?: Rule } | { error: string }> {
  const key = payload?.issueKey;
  if (typeof key !== 'string' || !ISSUE_KEY.test(key)) return { error: 'issueKey must look like INT-1.' };
  const text = payload?.text;
  if (typeof text !== 'string' || text.trim() === '' || text.trim().length > MAX_RULE_LENGTH) {
    return { error: `text must be non-blank and at most ${MAX_RULE_LENGTH} characters.` };
  }
  let ticket: Ticket;
  try {
    ticket = await readTicket(key);
  } catch {
    return { error: NO_ISSUE };
  }
  const accountId = payload?.context?.accountId;
  const owner = typeof accountId === 'string' && accountId !== '' ? accountId : undefined;
  try {
    return await propose(ticket, text.trim(), owner);
  } catch (e: any) {
    console.error(`[proposeRuleAction] ${e?.message ?? e}`);
    return { error: 'Could not propose the rule. Try again.' };
  }
}

// ---------- Web trigger: check results from a developer's machine ----------

type TriggerRequest = { method?: string; headers?: Record<string, string[] | string | undefined>; body?: string };
type TriggerResponse = { statusCode: number; headers: Record<string, string[]>; body: string };

const respond = (statusCode: number, body: object): TriggerResponse => ({
  statusCode,
  headers: { 'Content-Type': ['application/json'] },
  body: JSON.stringify(body),
});

function headerValue(headers: TriggerRequest['headers'], name: string): string | undefined {
  for (const [k, v] of Object.entries(headers ?? {})) {
    if (k.toLowerCase() !== name) continue;
    const value = Array.isArray(v) ? v[0] : v;
    if (typeof value === 'string') return value;
  }
  return undefined;
}

function tokenMatches(given: string | undefined): boolean {
  const expected = process.env.INTENT_TOKEN;
  if (!expected || typeof given !== 'string') return false;
  const a = Buffer.from(given, 'utf8');
  const b = Buffer.from(expected, 'utf8');
  return a.length === b.length && timingSafeEqual(a, b);
}

export async function checkResultsTrigger(request: TriggerRequest): Promise<TriggerResponse> {
  if ((request?.method ?? '').toUpperCase() !== 'POST') return respond(405, { error: 'Use POST.' });
  if (!tokenMatches(headerValue(request.headers, 'x-intent-token'))) return respond(401, { error: 'Unauthorized.' });
  const parsed = parseCheckReport(typeof request.body === 'string' ? request.body : '');
  if (!parsed.ok) return respond(400, { error: parsed.error });
  const spec = await store.getSpec(parsed.report.issueKey);
  if (!spec) return respond(404, { error: 'No spec for this issue.' });
  if (!matchesSpec(parsed.report, spec)) return respond(409, { error: 'Report does not match the current spec.' });
  await store.setReport(parsed.report);
  return respond(200, { ok: true });
}
