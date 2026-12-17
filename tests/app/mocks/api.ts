// @forge/api mock: a fake Jira answering the two REST paths the spec names.
import { state } from './state';

function pathOf(r: any): string {
  if (typeof r === 'string') return r;
  if (r && typeof r.value === 'string') return r.value;
  return String(r);
}

function respond(status: number, body: any) {
  const text = typeof body === 'string' ? body : JSON.stringify(body);
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: String(status),
    headers: { get: () => 'application/json' },
    json: async () => JSON.parse(text),
    text: async () => text,
  };
}

function fakeJira(as: 'user' | 'app') {
  return async (r: any, init?: any) => {
    const path = pathOf(r);
    const method = (init?.method ?? 'GET').toUpperCase();
    state.jiraCalls.push({ as, path, method });
    if (method !== 'GET') return respond(405, { errorMessages: ['read only fake'] });

    let m = path.match(/^\/rest\/api\/3\/issue\/([^/?]+)(\?.*)?$/);
    if (m) {
      const issue = state.issues.get(decodeURIComponent(m[1]));
      if (!issue) return respond(404, { errorMessages: ['Issue does not exist or you do not have permission to see it.'] });
      if (as === 'user' && !issue.readable) return respond(403, { errorMessages: ['Forbidden'] });
      return respond(200, {
        id: '10001',
        key: issue.key,
        fields: {
          summary: issue.summary,
          description: issue.description,
          project: { key: issue.project, id: '10000', name: issue.project },
          comment: {
            comments: issue.comments.map((body, i) => ({ id: String(i + 1), body })),
            total: issue.comments.length,
            maxResults: issue.comments.length,
            startAt: 0,
          },
        },
      });
    }
    m = path.match(/^\/rest\/api\/3\/project\/([^/?]+)(\?.*)?$/);
    if (m) {
      const p = state.projects.get(decodeURIComponent(m[1]));
      if (!p) return respond(404, { errorMessages: ['No project could be found'] });
      if (as === 'user' && !p.readable) return respond(403, { errorMessages: ['Forbidden'] });
      return respond(200, { key: decodeURIComponent(m[1]), id: '10000', name: 'Project' });
    }
    return respond(404, { errorMessages: ['fake Jira: unknown path ' + path] });
  };
}

const methods = (as: 'user' | 'app') => ({
  requestJira: fakeJira(as),
  requestConfluence: async () => respond(404, {}),
  requestBitbucket: async () => respond(404, {}),
  fetch: async () => {
    throw new Error('network disabled in tests');
  },
});

export const asUser = () => methods('user');
export const asApp = () => methods('app');
export const fetch = async () => {
  throw new Error('network disabled in tests');
};
export const requestJira = fakeJira('app');

export function route(strings: TemplateStringsArray, ...values: any[]) {
  let out = strings[0];
  values.forEach((v, i) => {
    out += encodeURIComponent(String(v)) + strings[i + 1];
  });
  return { value: out, toString: () => out };
}
export const assumeTrustedRoute = (s: string) => ({ value: s, toString: () => s });

const api = { asUser, asApp, fetch, requestJira };
export default api;
