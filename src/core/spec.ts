import type { Answer, Decision, IntentSpec, Rule, Ticket } from './types';

export function buildSpec(ticket: Ticket, answers: Answer[], rules: Rule[], now: string): IntentSpec {
  const answerDecisions: Decision[] = answers.map((a, i) => ({
    id: `a${i + 1}`,
    text: `Q: ${a.question} A: ${a.answer}${a.confirmed === false ? ' (default, not confirmed)' : ''}`,
    source: ticket.key,
  }));
  const ruleDecisions: Decision[] = rules.map((r) => ({ id: r.id, text: r.text, source: r.sourceIssue }));

  const parts: string[] = [`# ${ticket.summary} (${ticket.key})`];
  if (ticket.description !== '') parts.push(ticket.description);
  if (answerDecisions.length > 0) {
    parts.push(['## Decisions', ...answerDecisions.map((d) => `- ${d.id}: ${d.text}`)].join('\n'));
  }
  if (ruleDecisions.length > 0) {
    parts.push(['## Team rules', ...ruleDecisions.map((d) => `- ${d.id}: ${d.text} (from ${d.source})`)].join('\n'));
  }

  return {
    issueKey: ticket.key,
    createdAt: now,
    spec: parts.join('\n\n') + '\n',
    decisions: [...answerDecisions, ...ruleDecisions],
  };
}
