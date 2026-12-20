import { kvs, WhereConditions } from '@forge/kvs';
import type { CheckReport, IntentSpec, ProjectContext, Rule } from '../core/types';
import type { MonitorSummary } from '../core/build';
import type { StyleModel } from '../core/styles';

const MAX_RULES = 200;

export const getSpec = (issueKey: string) => kvs.get<IntentSpec>(`spec:${issueKey}`);
export const setSpec = (spec: IntentSpec) => kvs.set(`spec:${spec.issueKey}`, spec);

export const getReport = (issueKey: string) => kvs.get<CheckReport>(`report:${issueKey}`);
export const setReport = (report: CheckReport) => kvs.set(`report:${report.issueKey}`, report);

export const getRule = (projectKey: string, ruleId: string) => kvs.get<Rule>(`rule:${projectKey}:${ruleId}`);
export const saveRule = (rule: Rule) => kvs.set(`rule:${rule.projectKey}:${rule.id}`, rule);

export async function listRules(projectKey: string): Promise<Rule[]> {
  const rules: Rule[] = [];
  let cursor: string | undefined;
  do {
    let q = kvs
      .query()
      .where('key', WhereConditions.beginsWith(`rule:${projectKey}:`))
      .limit(Math.min(100, MAX_RULES - rules.length));
    if (cursor) q = q.cursor(cursor);
    const page = await q.getMany<Rule>();
    for (const r of page.results) rules.push(r.value);
    cursor = page.nextCursor;
  } while (cursor && rules.length < MAX_RULES);
  return rules.slice(0, MAX_RULES);
}

export const getContext = (projectKey: string) => kvs.get<ProjectContext>(`context:${projectKey}`);
export const setContext = (value: ProjectContext) => kvs.set(`context:${value.projectKey}`, value);
export const deleteContext = (projectKey: string) => kvs.delete(`context:${projectKey}`);

export const getMonitor = (issueKey: string) => kvs.get<MonitorSummary>(`monitor:${issueKey}`);
export const setMonitor = (summary: MonitorSummary) => kvs.set(`monitor:${summary.issueKey}`, summary);

const MAX_SPECS = 100;

/** Specs of a project's issues, newest first, at most 100. */
export async function listSpecs(projectKey: string): Promise<IntentSpec[]> {
  const specs: IntentSpec[] = [];
  let cursor: string | undefined;
  do {
    let q = kvs.query().where('key', WhereConditions.beginsWith(`spec:${projectKey}-`)).limit(100);
    if (cursor) q = q.cursor(cursor);
    const page = await q.getMany<IntentSpec>();
    for (const r of page.results) specs.push(r.value);
    cursor = page.nextCursor;
  } while (cursor && specs.length < MAX_SPECS);
  return specs.sort((a, b) => b.createdAt.localeCompare(a.createdAt)).slice(0, MAX_SPECS);
}

/** One person's learned question styles (src/core/styles.ts). */
export const getStyleModel = (accountId: string) => kvs.get<StyleModel>(`styles:${accountId}`);
export const setStyleModel = (m: StyleModel) => kvs.set(`styles:${m.accountId}`, m);
