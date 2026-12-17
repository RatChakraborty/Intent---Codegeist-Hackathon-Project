// Every Forge package is replaced by an offline fake. No test reaches a network.
import { beforeEach, vi } from 'vitest';
import { resetState } from './mocks/state';

vi.mock('@forge/kvs', async () => await import('./mocks/kvs'));
vi.mock('@forge/api', async () => await import('./mocks/api'));
vi.mock('@forge/llm', async () => await import('./mocks/llm'));
vi.mock('@forge/resolver', async () => await import('./mocks/resolver'));

beforeEach(() => {
  resetState();
  delete process.env.INTENT_TOKEN;
});
