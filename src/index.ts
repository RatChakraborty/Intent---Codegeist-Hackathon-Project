import Resolver from '@forge/resolver';
import * as h from './handlers';

const resolver = new Resolver();

/** Resolvers return `{ error }` with a readable message instead of failing silently. */
function define(name: string, fn: (req: any) => Promise<unknown>) {
  resolver.define(name, async (req) => {
    try {
      return await fn(req);
    } catch (e: any) {
      console.error(`[${name}] ${e?.message ?? e}`);
      const message = e instanceof Error && e.message ? e.message : 'Something went wrong.';
      return { error: message };
    }
  });
}

define('getState', h.getState);
define('findGaps', h.findGaps);
define('saveSpec', h.saveSpec);
define('proposeRule', h.proposeRule);
define('listRules', h.listRules);
define('updateRule', h.updateRule);
define('getContext', h.getContext);
define('setContext', h.setContext);

export const handler = resolver.getDefinitions();
export const getSpecAction = h.getSpecAction;
export const proposeRuleAction = h.proposeRuleAction;
export const checkResultsTrigger = h.checkResultsTrigger;
export const saveContextAction = h.saveContextAction;
