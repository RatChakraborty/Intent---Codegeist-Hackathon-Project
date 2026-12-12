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
