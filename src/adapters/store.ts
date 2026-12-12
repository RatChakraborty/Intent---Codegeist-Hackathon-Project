import { kvs, WhereConditions } from '@forge/kvs';
import type { CheckReport, IntentSpec, ProjectContext, Rule } from '../core/types';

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
