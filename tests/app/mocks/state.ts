import { vi } from 'vitest';

// Shared in-memory state for the Forge mocks. Kept on globalThis so every
// copy of a mock module (even after vi.resetModules) sees the same state.

export type FakeIssue = {
  key: string;
  project: string;
  summary: string;
  description: unknown; // ADF or null
  comments: unknown[]; // ADF bodies, oldest first
  readable: boolean; // false -> the user is forbidden
};

export type JiraCall = { as: 'user' | 'app'; path: string; method: string };
export type ResolverFn = (req: { payload?: any; context?: any }) => any;

type State = {
  kvs: Map<string, any>;
  kvsPageSize: number;
  kvsWrites: string[];
  issues: Map<string, FakeIssue>;
  projects: Map<string, { readable: boolean }>;
  jiraCalls: JiraCall[];
  resolvers: Map<string, ResolverFn>;
  chat: any; // vi.fn installed by the llm mock
};

const g = globalThis as any;
if (!g.__intentMockState) {
  g.__intentMockState = {
    kvs: new Map(),
    kvsPageSize: 5,
    kvsWrites: [],
    issues: new Map(),
    projects: new Map(),
    jiraCalls: [],
    resolvers: new Map(),
    chat: vi.fn(),
  } as State;
}
export const state: State = g.__intentMockState;

export function resetState() {
  state.kvs.clear();
  state.kvsPageSize = 5;
  state.kvsWrites.length = 0;
  state.issues.clear();
  state.projects.clear();
  state.jiraCalls.length = 0;
  if (state.chat && typeof state.chat.mockReset === 'function') state.chat.mockReset();
}

/** Deep copy of the store, for "nothing changed" assertions. */
export function snapshotKvs(): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, v] of [...state.kvs.entries()].sort(([a], [b]) => a.localeCompare(b))) {
    out[k] = JSON.stringify(v);
  }
  return out;
}
