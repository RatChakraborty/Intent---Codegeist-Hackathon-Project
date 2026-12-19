/** recommended is the 0-based index of the safest reasonable option (ADDENDUM-2 3.1). */
export type Gap = { question: string; options: string[]; why: string; recommended: number };
/** confirmed: false marks an answer taken from the recommended option without a person choosing it. */
export type Answer = { question: string; answer: string; confirmed?: boolean };
export type Ticket = { key: string; project: string; summary: string; description: string; comments: string[] };
export type Rule = {
  id: string; projectKey: string; text: string;
  scope: 'personal' | 'project'; owner: string;
  status: 'proposed' | 'approved' | 'disabled';
  sourceIssue: string; createdAt: string; reviewedBy?: string;
  /** Where the rule came from. Missing on rules made before ADDENDUM-2: treat as 'person' or 'agent' by owner. */
  source?: 'person' | 'agent' | 'monitor' | 'baseline';
  /** Monitor category of the denial that produced the rule, such as tls-disabled. */
  category?: string;
};
export type Decision = { id: string; text: string; source: string };
export type IntentSpec = { issueKey: string; createdAt: string; spec: string; decisions: Decision[] };
export type Verdict = 'followed' | 'violated' | 'unsure';
export type CheckResult = { id: string; verdict: Verdict; evidence: string };
export type CheckReport = {
  issueKey: string; specCreatedAt: string; model: string;
  checkedAt: string; results: CheckResult[];
};
export type AskJson = (model: string, system: string, user: string, name: string, schema: object) => Promise<any>;
export type ProjectContext = {
  projectKey: string; text: string; updatedAt: string;
  updatedBy: string; source: 'agent' | 'person';
};
