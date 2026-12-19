import api, { route } from '@forge/api';
import type { Ticket } from '../core/types';

const INLINE_JOIN = new Set(['paragraph', 'heading']);
const INLINE_TYPES = new Set(['text', 'hardBreak', 'mention', 'emoji', 'inlineCard', 'date', 'status']);

type Node = { type?: unknown; text?: unknown; content?: unknown; attrs?: Record<string, unknown> };

function children(node: Node): Node[] {
  return Array.isArray(node.content) ? (node.content as Node[]) : [];
}

function isInline(node: Node): boolean {
  return !!node && typeof node === 'object' && typeof node.type === 'string' && INLINE_TYPES.has(node.type);
}

function flat(node: unknown): string {
  if (node === null || node === undefined || typeof node !== 'object') return '';
  if (Array.isArray(node)) return joinChildren(node as Node[]);
  const n = node as Node;
  switch (n.type) {
    case 'text':
      return typeof n.text === 'string' ? n.text : '';
    case 'hardBreak':
      return '\n';
    case 'mention':
    case 'emoji':
      return typeof n.attrs?.text === 'string' ? n.attrs.text : '';
    case 'inlineCard':
      return typeof n.attrs?.url === 'string' ? n.attrs.url : '';
    default:
      if (typeof n.type === 'string' && INLINE_JOIN.has(n.type)) return children(n).map(flat).join('');
      return joinChildren(children(n));
  }
}

/** Consecutive inline nodes join with nothing between them; block nodes are separated by newlines. */
function joinChildren(nodes: Node[]): string {
  const out: string[] = [];
  let inlineRun: string[] | null = null;
  for (const c of nodes) {
    if (isInline(c)) {
      if (!inlineRun) {
        inlineRun = [];
        out.push('');
      }
      inlineRun.push(flat(c));
      out[out.length - 1] = inlineRun.join('');
    } else {
      inlineRun = null;
      out.push(flat(c));
    }
  }
  return out.join('\n');
}

/** Returns the plain text of an Atlassian Document Format tree. */
export function flattenAdf(node: unknown): string {
  return flat(node);
}

const MAX_TEXT = 20_000;
const MAX_COMMENTS = 20;

export class NotAccessibleError extends Error {
  constructor(what = 'Issue') {
    super(`${what} not found or you do not have permission to see it.`);
  }
}

/** Reads a ticket as the invoking user. Throws when the response is not ok. */
export async function readTicket(key: string): Promise<Ticket> {
  const res = await api
    .asUser()
    .requestJira(route`/rest/api/3/issue/${key}?fields=summary,description,comment,project`);
  if (!res.ok) {
    console.warn(`[jira] read issue failed with status ${res.status}`);
    throw new NotAccessibleError();
  }
  const data: any = await res.json();
  const f = data?.fields ?? {};
  let description = flattenAdf(f.description ?? null);
  if (typeof f.description === 'string') description = f.description;
  description = description.slice(0, MAX_TEXT);

  const all: unknown[] = Array.isArray(f.comment?.comments) ? f.comment.comments : [];
  const recent = all.slice(-MAX_COMMENTS).map((c: any) =>
    typeof c?.body === 'string' ? c.body : flattenAdf(c?.body ?? null),
  );
  // Keep the newest comments that fit in the remaining budget.
  let budget = MAX_TEXT - description.length;
  const kept: string[] = [];
  for (let i = recent.length - 1; i >= 0 && budget > 0; i--) {
    const c = recent[i].slice(0, budget);
    kept.unshift(c);
    budget -= c.length;
  }

  return {
    key: String(data?.key ?? key),
    project: String(f.project?.key ?? ''),
    summary: String(f.summary ?? ''),
    description,
    comments: kept,
  };
}

/** True when the invoking user can see the project. */
export async function canSeeProject(projectKey: string): Promise<boolean> {
  const res = await api.asUser().requestJira(route`/rest/api/3/project/${projectKey}`);
  return res.ok;
}

/** Reads an issue property as the invoking user, or null when it is missing or unreadable. */
export async function readIssueProperty(key: string, property: string): Promise<unknown> {
  const res = await api.asUser().requestJira(route`/rest/api/3/issue/${key}/properties/${property}`);
  if (!res.ok) return null;
  const data: any = await res.json();
  return data?.value ?? null;
}

/**
 * Writes an issue property as the invoking user, so it needs their permission to edit the issue.
 * Returns whether Jira accepted it.
 */
export async function writeIssueProperty(key: string, property: string, value: unknown): Promise<boolean> {
  const res = await api.asUser().requestJira(route`/rest/api/3/issue/${key}/properties/${property}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(value),
  });
  if (!res.ok) console.warn(`[jira] write issue property failed with status ${res.status}`);
  return res.ok;
}
