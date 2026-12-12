import { list } from '@forge/llm';
import { askForJson } from './adapters/llm';

// TEMPORARY (phase 0): one small model call to confirm Forge LLMs and billing work. Removed in phase 1.
export async function modelCheck(): Promise<{ ok: boolean; reply: string; models: string[] }> {
  const models = await list().then((r) => r.models.map((m) => `${m.model} (${m.status})`)).catch(() => []);
  const out = await askForJson(
    'claude-haiku-5-5',
    'Reply with the word ready using the tool.',
    'Are you there?',
    'reply',
    { type: 'object', properties: { word: { type: 'string' } }, required: ['word'] },
  );
  return { ok: true, reply: String(out?.word ?? ''), models };
}
