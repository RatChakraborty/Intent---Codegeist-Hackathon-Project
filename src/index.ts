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
define('loadBaseline', h.loadBaseline);
define('feedbackQuestions', h.feedbackQuestions);
define('getContext', h.getContext);
define('setContext', h.setContext);
define('getBuildReport', h.getBuildReport);
define('projectDashboard', h.projectDashboard);

export const handler = resolver.getDefinitions();
export const getSpecAction = h.getSpecAction;
export const proposeRuleAction = h.proposeRuleAction;
/**
 * The web trigger uses a static response (manifest outputs) so the app stays eligible for Runs on
 * Atlassian: the handler still runs and stores data, and the status picks one of the fixed outputs.
 */
const STATIC_OUTPUTS = new Set([200, 400, 401, 404, 405, 409]);
export const checkResultsTrigger = async (request: any) => {
  const res = await h.checkResultsTrigger(request);
  const status = STATIC_OUTPUTS.has(res.statusCode) ? res.statusCode : 400;
  return { ...res, statusCode: status, outputKey: `status-${status}` };
};
export const saveContextAction = h.saveContextAction;
