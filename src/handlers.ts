import { randomUUID, timingSafeEqual } from 'crypto';
import { askForJson } from './adapters/llm';
import { canSeeProject, readIssueProperty, readTicket, writeIssueProperty } from './adapters/jira';
import * as store from './adapters/store';
import { findGaps as coreFindGaps } from './core/gaps';
import { buildSpec } from './core/spec';
import { DASHBOARD_AUTHOR, isContextBody, newContext, parseContextBody } from './core/context';
import { buildRow, isMonitorBody, parseMonitorBody, type BuildRow, type MonitorSummary } from './core/build';
import { decideRule, MAX_RULE_LENGTH, newRule, reviewRule, usableRules } from './core/rules';
import { matchesSpec, parseCheckReport } from './core/results';
import { isLessonsBody, lessonRules, parseLessons } from './core/lessons';
import { baselineRules } from './core/baseline';
import { feedbackQuestions as coreFeedback } from './core/feedback';
import { GAPS_MODEL } from './core/gaps';
import {
  mergeTrace, readTrace, TRACE_PROPERTY, traceAnswers, traceContext, traceQuestions, traceRules,
  type TracePatch,
} from './core/trace';
import {
  chooseStyle, favouriteStyle, isGapType, isStyle, promptFor, readModel, rewards, updateModel,
  type Asked, type GapType, type Response, type Style,
} from './core/styles';
import type { Answer, CheckReport, Gap, IntentSpec, ProjectContext, Rule, Ticket } from './core/types';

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

/** What the panel shows about the person's learned styles. */
type Learned = { answered: number; favourite: Style };

export async function findGaps(
  req: Req,
): Promise<{ gaps: Gap[]; applied: Rule[]; contextUpdatedAt?: string; asked: Asked[]; learned: Learned }> {
  const key = issueKeyOf(req);
  const accountId = accountIdOf(req);
  const ticket = await readTicket(key);
  const [allRules, context, stored] = await Promise.all([
    store.listRules(ticket.project),
    store.getContext(ticket.project),
    store.getStyleModel(accountId).catch(() => undefined),
  ]);
  const rules = usableRules(allRules, accountId);
  const started = Date.now();
  let raw: any;
  const ask: typeof askForJson = async (...args) => (raw = await askForJson(...args));
  const result = await coreFindGaps(ticket, rules, ask, context?.text);
  const model = readModel(stored, accountId, new Date().toISOString());
  const asked = askedFor(result.gaps, raw, model);
  console.log(
    `[findGaps] ${Date.now() - started} ms, ${result.gaps.length} gaps, ${result.applied.length} rules, context ${context ? 'yes' : 'no'}, styles ${asked.map((a) => a.style).join(',')}`,
  );
  await recordTrace(key, {
    context: traceContext(context),
    gaps: { at: new Date().toISOString(), model: GAPS_MODEL, questions: traceQuestions(result.gaps), appliedRules: traceRules(result.applied) },
  });
  const learned: Learned = { answered: model.answered, favourite: favouriteStyle(model) };
  const out = { ...result, asked, learned };
  return context ? { ...out, contextUpdatedAt: context.updatedAt } : out;
}

/** Picks each question's style from the person's model, using the type and scenario the model gave. */
function askedFor(gaps: Gap[], raw: any, model: ReturnType<typeof readModel>): Asked[] {
  const items: any[] = Array.isArray(raw?.gaps) ? raw.gaps : [];
  const norm = (s: unknown) => (typeof s === 'string' ? s.trim().toLowerCase().replace(/\s+/g, '') : '');
  return gaps.map((g) => {
    const r = items.find((x) => norm(x?.question) === norm(g.question));
    const type: GapType = isGapType(r?.type) ? r.type : 'scope';
    const scenario = typeof r?.scenario === 'string' ? r.scenario.slice(0, 600) : '';
    let style = chooseStyle(model, type);
    if (style === 'scenario' && scenario.trim() === '') style = 'open';
    return { style, type, prompt: promptFor(g, style, scenario) };
  });
}

/**
 * Updates the issue's `intent-trace` property for the local dashboard (DISTILL_DASHBOARD_SPEC A.2.6).
 * A failure here is logged and never stops the action the person asked for.
 */
async function recordTrace(issueKey: string, patch: TracePatch): Promise<void> {
  try {
    const now = new Date().toISOString();
    const existing = readTrace(await readIssueProperty(issueKey, TRACE_PROPERTY), issueKey, now);
    await writeIssueProperty(issueKey, TRACE_PROPERTY, mergeTrace(existing, patch, now));
  } catch (e: any) {
    console.warn(`[trace] not recorded: ${e?.name ?? 'Error'}`);
  }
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
    const answer: Answer = { question: a.question.trim(), answer: a.answer.trim() };
    if (a.confirmed === false) answer.confirmed = false; // recommended option nobody chose (ADDENDUM-2 3.2)
    return answer;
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
  await learnStyles(accountId, p.asked, answers);
  await recordTrace(key, {
    context: traceContext(await store.getContext(ticket.project)),
    spec: {
      createdAt: spec.createdAt,
      answers: traceAnswers(answers),
      ruleIds: rules.map((r) => r.id),
      decisions: spec.decisions.map((d) => ({ id: d.id, text: d.text, source: d.source })),
    },
  });
  return spec;
}

const RESPONSES = new Set<Response>(['picked', 'typed', 'none']);

/**
 * Updates the person's style model from how they answered: payload.asked holds, per question,
 * its style, gap type and whether they picked an option, typed an answer or left it.
 * A failure here is logged and never stops saving the spec.
 */
async function learnStyles(accountId: string, asked: unknown, answers: Answer[]): Promise<void> {
  if (!Array.isArray(asked) || asked.length === 0 || asked.length > MAX_ANSWERS) return;
  try {
    const items = asked.flatMap((a: any) => {
      if (!a || !isStyle(a.style) || !isGapType(a.type) || !RESPONSES.has(a.response) || !isText(a.question, MAX_ANSWER_LENGTH)) return [];
      const ans = answers.find((x) => x.question === a.question.trim());
      const response: Response = a.response === 'typed' && !ans ? 'none' : a.response;
      return [{ style: a.style as Style, type: a.type as GapType, response, question: a.question.trim(), answer: ans?.answer ?? '' }];
    });
    if (items.length === 0) return;
    const r = await rewards(items, askForJson);
    const now = new Date().toISOString();
    const model = readModel(await store.getStyleModel(accountId), accountId, now);
    items.forEach((it, i) => {
      const reward = r[i];
      if (reward !== null && reward !== undefined) updateModel(model, it.type, it.style, reward, now);
    });
    await store.setStyleModel(model);
    console.log(`[styles] learned from ${items.length} answers, ${model.answered} in all`);
  } catch (e: any) {
    console.warn(`[styles] not updated: ${e?.name ?? 'Error'}`);
  }
}

/** Review after a check: up to three questions whose answers can become rules (ADDENDUM-2 3.3). */
export async function feedbackQuestions(req: Req): Promise<{ questions: Gap[] }> {
  const key = issueKeyOf(req);
  accountIdOf(req);
  const ticket = await readTicket(key);
  const [spec, report, rules] = await Promise.all([
    store.getSpec(key),
    store.getReport(key),
    store.listRules(ticket.project),
  ]);
  if (!spec || !report || !matchesSpec(report, spec)) {
    throw new UserError('There is no current check result for this issue to review.');
  }
  const monitorRules = rules.filter((r) => r.source === 'monitor' && r.sourceIssue === key);
  const questions = await coreFeedback(spec, report, monitorRules, askForJson);
  await recordTrace(key, { feedback: { at: new Date().toISOString(), questions: traceQuestions(questions) } });
  return { questions };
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
  rule.source = owner ? 'person' : 'agent';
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

export async function listRules(req: Req): Promise<Rule[]> {
  return store.listRules(projectKeyOf(req));
}

/** Adds the security baseline as proposed rules; a person approves each one (ADDENDUM-2 section 6). */
export async function loadBaseline(req: Req): Promise<{ added: number; rules: Rule[] }> {
  const projectKey = projectKeyOf(req);
  const accountId = accountIdOf(req);
  const added = baselineRules({
    projectKey,
    existing: await store.listRules(projectKey),
    owner: accountId,
    now: new Date().toISOString(),
    newId: randomUUID,
  });
  for (const rule of added) await store.saveRule(rule);
  return { added: added.length, rules: await store.listRules(projectKey) };
}

/** Approve, disable or edit a rule. Reachable only from the Jira UI: no action exposes it. */
export async function updateRule(req: Req): Promise<Rule> {
  const projectKey = projectKeyOf(req);
  const accountId = accountIdOf(req);
  const p = req.payload ?? {};
  if (typeof p.id !== 'string' || p.id === '' || p.id.length > 100) throw new UserError('Unknown rule.');
  if (!['approve', 'disable', 'edit'].includes(p.action)) throw new UserError('Unknown rule action.');
  if (p.action === 'edit' && (typeof p.text !== 'string' || p.text.trim() === '' || p.text.trim().length > MAX_RULE_LENGTH)) {
    throw new UserError(`A rule must be non-blank and at most ${MAX_RULE_LENGTH} characters.`);
  }
  const rule = await store.getRule(projectKey, p.id);
  if (!rule) throw new UserError('That rule no longer exists.');
  const updated = reviewRule(rule, p.action === 'edit' ? { action: 'edit', text: p.text } : { action: p.action }, accountId);
  await store.saveRule(updated);
  return updated;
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
  const body = typeof request.body === 'string' ? request.body : '';
  if (isLessonsBody(body)) return receiveLessons(body);
  if (isContextBody(body)) return receiveContext(body);
  if (isMonitorBody(body)) return receiveMonitor(body);
  const parsed = parseCheckReport(typeof request.body === 'string' ? request.body : '');
  if (!parsed.ok) return respond(400, { error: parsed.error });
  const spec = await store.getSpec(parsed.report.issueKey);
  if (!spec) return respond(404, { error: 'No spec for this issue.' });
  if (!matchesSpec(parsed.report, spec)) return respond(409, { error: 'Report does not match the current spec.' });
  await store.setReport(parsed.report);
  return respond(200, { ok: true });
}

/** Monitor lessons become proposed project rules; a person approves them on the rules page. */
async function receiveLessons(body: string): Promise<TriggerResponse> {
  const parsed = parseLessons(body);
  if (!parsed.ok) return respond(400, { error: parsed.error });
  const spec = await store.getSpec(parsed.issueKey);
  if (!spec) return respond(404, { error: 'No spec for this issue.' });
  const projectKey = parsed.issueKey.slice(0, parsed.issueKey.lastIndexOf('-'));
  const rules = lessonRules({
    existing: await store.listRules(projectKey),
    lessons: parsed.lessons,
    issueKey: parsed.issueKey,
    now: new Date().toISOString(),
    newId: randomUUID,
  });
  for (const rule of rules) await store.saveRule(rule);
  return respond(200, { ok: true, proposed: rules.length });
}

/**
 * Project context from the local dashboard. Like lessons, it needs the web trigger token and an
 * issue with a spec, so only a repository where Intent is installed for that project can set it.
 * Empty text removes the context.
 */
async function receiveContext(body: string): Promise<TriggerResponse> {
  const parsed = parseContextBody(body);
  if (!parsed.ok) return respond(400, { error: parsed.error });
  if (!(await store.getSpec(parsed.issueKey))) return respond(404, { error: 'No spec for this issue.' });
  const projectKey = parsed.issueKey.slice(0, parsed.issueKey.lastIndexOf('-'));
  if (parsed.text.trim() === '') {
    await store.deleteContext(projectKey);
    return respond(200, { ok: true });
  }
  try {
    await store.setContext(newContext({
      projectKey, text: parsed.text, updatedBy: DASHBOARD_AUTHOR, source: 'person', now: new Date().toISOString(),
    }));
  } catch (e: any) {
    return respond(400, { error: e.message });
  }
  return respond(200, { ok: true });
}

/** The Monitor's summary of a build, for the Build report. Replaces the previous summary for the issue. */
async function receiveMonitor(body: string): Promise<TriggerResponse> {
  const parsed = parseMonitorBody(body, new Date().toISOString());
  if (!parsed.ok) return respond(400, { error: parsed.error });
  if (!(await store.getSpec(parsed.summary.issueKey))) return respond(404, { error: 'No spec for this issue.' });
  await store.setMonitor(parsed.summary);
  return respond(200, { ok: true });
}

// ---------- Build report and project dashboard ----------

/** The issue's Build report: the dashboard row plus the Monitor's blocked calls. */
export async function getBuildReport(req: Req): Promise<{ row: BuildRow | null; monitor: MonitorSummary | null; lessonRules: Rule[] }> {
  const key = issueKeyOf(req);
  accountIdOf(req);
  const projectKey = key.slice(0, key.lastIndexOf('-'));
  const [spec, report, monitor, rules] = await Promise.all([
    store.getSpec(key), store.getReport(key), store.getMonitor(key), store.listRules(projectKey),
  ]);
  const lessonRules = rules.filter((r) => r.source === 'monitor' && r.sourceIssue === key);
  if (!spec) return { row: null, monitor: monitor ?? null, lessonRules };
  return { row: buildRow(spec, report, monitor, rules), monitor: monitor ?? null, lessonRules };
}

/** Every issue in the project with a spec, newest first, for the Dashboard tab. */
export async function projectDashboard(req: Req): Promise<{ rows: BuildRow[]; contextUpdatedAt: string | null }> {
  const projectKey = projectKeyOf(req);
  accountIdOf(req);
  const [specs, rules, context] = await Promise.all([
    store.listSpecs(projectKey), store.listRules(projectKey), store.getContext(projectKey),
  ]);
  const rows = await Promise.all(
    specs.map(async (spec) => {
      const [report, monitor] = await Promise.all([store.getReport(spec.issueKey), store.getMonitor(spec.issueKey)]);
      return buildRow(spec, report, monitor, rules);
    }),
  );
  return { rows, contextUpdatedAt: context?.updatedAt ?? null };
}

// ---------- Project context ----------

export async function getContext(req: Req): Promise<ProjectContext | null> {
  return (await store.getContext(projectKeyOf(req))) ?? null;
}

export async function setContext(req: Req): Promise<ProjectContext | null> {
  const projectKey = projectKeyOf(req);
  const accountId = accountIdOf(req);
  const text = req.payload?.text;
  if (typeof text !== 'string') throw new UserError('Project context must be text.');
  if (text.trim() === '') {
    await store.deleteContext(projectKey);
    return null;
  }
  let context: ProjectContext;
  try {
    context = newContext({ projectKey, text, updatedBy: accountId, source: 'person', now: new Date().toISOString() });
  } catch (e: any) {
    throw new UserError(e.message);
  }
  await store.setContext(context);
  return context;
}

const NO_PROJECT = 'Project not found or you do not have permission to see it.';

export async function saveContextAction(payload: any): Promise<{ saved: true; updatedAt: string } | { error: string }> {
  const projectKey = payload?.projectKey;
  if (typeof projectKey !== 'string' || !PROJECT_KEY.test(projectKey)) {
    return { error: 'projectKey must be a Jira project key such as INT.' };
  }
  const accountId = payload?.context?.accountId;
  let context: ProjectContext;
  try {
    context = newContext({
      projectKey,
      text: payload?.text,
      updatedBy: typeof accountId === 'string' && accountId !== '' ? accountId : 'agent',
      source: 'agent',
      now: new Date().toISOString(),
    });
  } catch (e: any) {
    return { error: e?.message ?? 'Invalid project context.' };
  }
  let visible = false;
  try {
    visible = await canSeeProject(projectKey);
  } catch {
    visible = false;
  }
  if (!visible) return { error: NO_PROJECT };
  await store.setContext(context);
  return { saved: true, updatedAt: context.updatedAt };
}
