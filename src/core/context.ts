import type { ProjectContext } from './types';

export const MAX_CONTEXT_LENGTH = 8000;

export function newContext(args: {
  projectKey: string; text: string; updatedBy: string; source: 'agent' | 'person'; now: string;
}): ProjectContext {
  if (typeof args.text !== 'string') throw new Error('Project context must be text.');
  const text = args.text.trim();
  if (text === '') throw new Error('Project context is empty.');
  if (text.length > MAX_CONTEXT_LENGTH) {
    throw new Error(`Project context is longer than ${MAX_CONTEXT_LENGTH} characters.`);
  }
  return { projectKey: args.projectKey, text, updatedAt: args.now, updatedBy: args.updatedBy, source: args.source };
}

/** The web trigger body that sets project context from the local dashboard (DISTILL_DASHBOARD_SPEC A.10). */
export const DASHBOARD_AUTHOR = 'intent-dashboard';
const CONTEXT_ISSUE_KEY = /^[A-Z][A-Z0-9_]+-[0-9]+$/;

export function isContextBody(body: string): boolean {
  if (typeof body !== 'string' || body.length > 100_000) return false;
  try {
    const d = JSON.parse(body);
    return !!d && typeof d === 'object' && !Array.isArray(d) && d.kind === 'context';
  } catch {
    return false;
  }
}

export function parseContextBody(body: string): { ok: true; issueKey: string; text: string } | { ok: false; error: string } {
  let d: any;
  try {
    d = JSON.parse(body);
  } catch {
    return { ok: false, error: 'Body is not valid JSON.' };
  }
  if (!d || typeof d !== 'object' || d.kind !== 'context') return { ok: false, error: 'kind must be "context".' };
  if (typeof d.issueKey !== 'string' || !CONTEXT_ISSUE_KEY.test(d.issueKey)) return { ok: false, error: 'issueKey is invalid.' };
  if (typeof d.text !== 'string') return { ok: false, error: 'text must be a string.' };
  return { ok: true, issueKey: d.issueKey, text: d.text };
}
