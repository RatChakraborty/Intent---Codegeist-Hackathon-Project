import type { AskJson, Rule, Ticket } from './types';
import { RULE_DECISION_PROMPT, RULE_DECISION_SCHEMA, RULE_DECISION_TOOL } from '../prompts/ruleDecision';

export const RULE_MODEL = 'claude-haiku-5-5';
export const MAX_RULE_LENGTH = 300;

export function usableRules(rules: Rule[], accountId: string): Rule[] {
  return rules.filter((r) => r.status === 'approved' && (r.scope === 'project' || r.owner === accountId));
}

export async function decideRule(
  ticket: Ticket,
  text: string,
  ask: AskJson,
): Promise<{ isRule: boolean; scope: 'personal' | 'project' }> {
  const user = JSON.stringify({ ticket: { key: ticket.key, summary: ticket.summary }, statement: text });
  const out = await ask(RULE_MODEL, RULE_DECISION_PROMPT, user, RULE_DECISION_TOOL, RULE_DECISION_SCHEMA);
  const isRule = !!out && typeof out === 'object' && out.is_rule === true;
  const scope = out && typeof out === 'object' && out.scope === 'personal' ? 'personal' : 'project';
  return { isRule, scope };
}

function cleanText(text: unknown): string {
  if (typeof text !== 'string') throw new Error('Rule text must be a string.');
  const t = text.trim();
  if (t === '') throw new Error('Rule text is empty.');
  if (t.length > MAX_RULE_LENGTH) throw new Error(`Rule text is longer than ${MAX_RULE_LENGTH} characters.`);
  return t;
}

export function newRule(args: {
  ticket: Ticket; text: string; scope: Rule['scope']; owner: string; id: string; now: string;
}): Rule {
  return {
    id: args.id,
    projectKey: args.ticket.project,
    text: cleanText(args.text),
    scope: args.scope,
    owner: args.owner,
    status: 'proposed',
    sourceIssue: args.ticket.key,
    createdAt: args.now,
  };
}

export function reviewRule(
  rule: Rule,
  change: { action: 'approve' | 'disable' | 'edit'; text?: string },
  reviewer: string,
): Rule {
  switch (change.action) {
    case 'approve':
      return { ...rule, status: 'approved', reviewedBy: reviewer };
    case 'disable':
      return { ...rule, status: 'disabled', reviewedBy: reviewer };
    case 'edit': {
      const { reviewedBy: _removed, ...rest } = rule;
      return { ...rest, text: cleanText(change.text), status: 'proposed' };
    }
    default:
      throw new Error('Unknown rule action.');
  }
}
