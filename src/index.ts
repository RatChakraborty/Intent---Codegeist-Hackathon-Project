import Resolver from '@forge/resolver';
import { modelCheck } from './handlers';

const resolver = new Resolver();
resolver.define('modelCheck', async () => {
  try {
    return await modelCheck();
  } catch (e: any) {
    return { error: e?.message ?? String(e) };
  }
});

export const handler = resolver.getDefinitions();
