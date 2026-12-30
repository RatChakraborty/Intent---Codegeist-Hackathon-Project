import React, { useEffect, useState } from 'react';
import ForgeReconciler, {
  Box,
  Button,
  DynamicTable,
  EmptyState,
  Heading,
  Inline,
  Link,
  Lozenge,
  SectionMessage,
  Spinner,
  Stack,
  Tab,
  TabList,
  TabPanel,
  Tabs,
  Text,
  TextArea,
  User,
} from '@forge/react';
import { invoke } from '@forge/bridge';
import type { ProjectContext, Rule } from '../core/types';
import { projectCoverage, type BuildRow } from '../core/build';
import { Stat, coverageText } from './buildReport';

const MAX_CONTEXT = 8000;
const MAX_RULE = 300;

type Change = { id: string; action: 'approve' | 'disable' | 'edit'; text?: string };

async function call<T>(name: string, payload?: Record<string, unknown>): Promise<T> {
  let r: any;
  try {
    r = await invoke(name, payload);
  } catch (e: any) {
    throw new Error(e?.message ? `Request failed: ${e.message}` : 'Request failed. Try again.');
  }
  if (r && typeof r === 'object' && typeof r.error === 'string') throw new Error(r.error);
  return r as T;
}

/** "19 Dec 2026, 09:23", or "" when the value is not a date. */
function when(iso: string | undefined): string {
  const d = iso ? new Date(iso) : null;
  if (!d || Number.isNaN(d.getTime())) return '';
  return d.toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

const isAccount = (id: string | undefined): id is string =>
  !!id && id !== 'agent' && id !== 'intent-monitor' && id !== 'intent-dashboard';

/** Where a rule came from, as a short label. */
const Source = ({ rule }: { rule: Rule }) => {
  if (rule.source === 'baseline') return <Lozenge appearance="new">Security baseline</Lozenge>;
  if (rule.source === 'monitor' || rule.owner === 'intent-monitor') {
    return (
      <Stack space="space.050">
        <Lozenge appearance="removed">Monitor</Lozenge>
        <Text size="small">{rule.category ? `Blocked a ${rule.category} change on ${rule.sourceIssue}` : `On ${rule.sourceIssue}`}</Text>
      </Stack>
    );
  }
  if (rule.source === 'agent' || rule.owner === 'agent') {
    return (
      <Stack space="space.050">
        <Lozenge appearance="moved">Agent</Lozenge>
        <Text size="small">On {rule.sourceIssue}</Text>
      </Stack>
    );
  }
  return (
    <Stack space="space.050">
      <Lozenge appearance="inprogress">Person</Lozenge>
      <Text size="small">On {rule.sourceIssue}</Text>
    </Stack>
  );
};

const Person = ({ id }: { id: string | undefined }) =>
  isAccount(id) ? <User accountId={id} /> : <Text>{id === 'agent' ? 'An agent' : id === 'intent-monitor' ? 'Intent monitor' : id === 'intent-dashboard' ? 'Intent dashboard' : 'Unknown'}</Text>;

const RuleText = ({ rule, editing, draft, setDraft, busy }: {
  rule: Rule; editing: boolean; draft: string; setDraft: (t: string) => void; busy: boolean;
}) =>
  editing ? (
    <Stack space="space.050">
      <TextArea name={`rule-${rule.id}`} value={draft} isDisabled={busy} isInvalid={draft.trim().length > MAX_RULE}
        onChange={(e: any) => setDraft(e?.target?.value ?? '')} />
      <Text size="small">{draft.trim().length} / {MAX_RULE} characters. Saving an edit sends the rule back for review.</Text>
    </Stack>
  ) : (
    <Stack space="space.050">
      <Text>{rule.text}</Text>
      {rule.scope === 'personal' ? <Lozenge>Only for its author</Lozenge> : null}
    </Stack>
  );

const RulesTable = ({ rules, busy, onChange, empty }: {
  rules: Rule[]; busy: boolean; onChange: (c: Change) => Promise<boolean>; empty: { header: string; description: string };
}) => {
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState('');

  if (rules.length === 0) return <EmptyState header={empty.header} description={empty.description} width="wide" />;

  const head = {
    cells: [
      { key: 'rule', content: 'Rule', width: 46 },
      { key: 'source', content: 'Source', width: 18 },
      { key: 'by', content: 'Proposed by', width: 14 },
      { key: 'actions', content: '', width: 22 },
    ],
  };

  const rows = rules.map((rule) => {
    const isEditing = editing === rule.id;
    const actions = isEditing ? (
      <Inline space="space.100">
        <Button appearance="primary" isDisabled={busy || draft.trim() === '' || draft.trim().length > MAX_RULE}
          onClick={async () => { if (await onChange({ id: rule.id, action: 'edit', text: draft })) setEditing(null); }}>
          Save
        </Button>
        <Button appearance="subtle" isDisabled={busy} onClick={() => setEditing(null)}>Cancel</Button>
      </Inline>
    ) : (
      <Inline space="space.100" shouldWrap>
        {rule.status !== 'approved' ? (
          <Button appearance="primary" isDisabled={busy} onClick={() => onChange({ id: rule.id, action: 'approve' })}>
            {rule.status === 'disabled' ? 'Turn on' : 'Approve'}
          </Button>
        ) : null}
        <Button isDisabled={busy} onClick={() => { setDraft(rule.text); setEditing(rule.id); }}>Edit</Button>
        {rule.status !== 'disabled' ? (
          <Button appearance="subtle" isDisabled={busy} onClick={() => onChange({ id: rule.id, action: 'disable' })}>
            {rule.status === 'proposed' ? 'Dismiss' : 'Turn off'}
          </Button>
        ) : null}
      </Inline>
    );
    return {
      key: rule.id,
      cells: [
        { key: 'rule', content: <RuleText rule={rule} editing={isEditing} draft={draft} setDraft={setDraft} busy={busy} /> },
        { key: 'source', content: <Source rule={rule} /> },
        { key: 'by', content: <Stack space="space.050"><Person id={rule.owner} /><Text size="small">{when(rule.createdAt)}</Text></Stack> },
        { key: 'actions', content: actions },
      ],
    };
  });

  return <DynamicTable head={head} rows={rows} rowsPerPage={20} label="Rules" />;
};

const ContextTab = () => {
  const [context, setContext] = useState<ProjectContext | null>(null);
  const [text, setText] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState('');

  const valid = (c: any): ProjectContext | null => (c && typeof c.text === 'string' && c.text !== '' ? c : null);

  useEffect(() => {
    call<ProjectContext | null>('getContext')
      .then((c) => {
        setContext(valid(c));
        setText(valid(c)?.text ?? '');
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const save = async (value: string) => {
    setBusy(true);
    setError('');
    setSaved('');
    try {
      const c = valid(await call<ProjectContext | null>('setContext', { text: value }));
      setContext(c);
      setText(c?.text ?? '');
      setSaved(c ? 'Project context saved. Find gaps uses it from now on.' : 'Project context removed.');
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const length = text.trim().length;
  const changed = text.trim() !== (context?.text ?? '').trim();

  return (
    <Box paddingBlock="space.200">
      <Stack space="space.200">
        <Text>
          A short summary of this project's code: stack, main endpoints, data models, existing limits and conventions.
          Find gaps reads it so it does not ask about things the code already settles. Claude Code can write it with the
          save-context tool, or you can write it here.
        </Text>
        {loading ? <Spinner label="Loading project context" /> : (
          <Stack space="space.100">
            {context ? (
              <Inline space="space.100" alignBlock="center" shouldWrap>
                <Lozenge appearance={context.source === 'agent' ? 'moved' : 'inprogress'}>
                  {context.source === 'agent' ? 'Written by an agent' : 'Written by a person'}
                </Lozenge>
                <Text size="small">Last updated {when(context.updatedAt)} by</Text>
                <Person id={context.updatedBy} />
              </Inline>
            ) : (
              <SectionMessage appearance="information" title="No project context yet">
                <Text>Without it, Find gaps may ask about things your code already settles. Paste a summary below, or ask Claude Code to run save-context.</Text>
              </SectionMessage>
            )}
            <TextArea name="project-context" minimumRows={10} isDisabled={busy} isInvalid={length > MAX_CONTEXT}
              placeholder="Example: Python 3.12 service, Flask. Tasks API at /tasks (CRUD, JSON). Store is in memory. All times are UTC. Errors return {error}."
              value={text} onChange={(e: any) => setText(e?.target?.value ?? '')} />
            <Inline space="space.100" alignBlock="center" shouldWrap>
              <Button appearance="primary" onClick={() => save(text)} isDisabled={busy || !changed || length === 0 || length > MAX_CONTEXT}>
                Save context
              </Button>
              {context ? (
                <Button appearance="subtle" isDisabled={busy} onClick={() => save('')}>Remove context</Button>
              ) : null}
              <Text size="small">{length.toLocaleString()} / {MAX_CONTEXT.toLocaleString()} characters</Text>
              {busy ? <Spinner size="small" label="Saving" /> : null}
            </Inline>
          </Stack>
        )}
        {saved ? <SectionMessage appearance="success"><Text>{saved}</Text></SectionMessage> : null}
        {error ? <SectionMessage appearance="error"><Text>{error}</Text></SectionMessage> : null}
      </Stack>
    </Box>
  );
};

/** One row per issue with a spec: was it checked, what the Monitor stopped, what it taught. */
const DashboardTab = ({ toReview }: { toReview: number }) => {
  const [data, setData] = useState<{ rows: BuildRow[]; contextUpdatedAt: string | null } | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    call<{ rows: BuildRow[]; contextUpdatedAt: string | null }>('projectDashboard')
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <SectionMessage appearance="error"><Text>{error}</Text></SectionMessage>;
  if (!data) return <Spinner label="Loading dashboard" />;
  if (data.rows.length === 0) {
    return (
      <EmptyState
        header="No issues built with Intent yet"
        description="Open an issue, use Find gaps and Build spec in the Intent panel, then build it with Claude Code. Each issue with a spec appears here."
      />
    );
  }

  const rows = data.rows;
  const checked = rows.filter((r) => r.check);
  const { followed, total, outOfDate } = projectCoverage(rows);
  const stopped = rows.reduce((n, r) => n + (r.monitor?.stopped ?? 0), 0);
  const through = rows.reduce((n, r) => n + (r.monitor?.wentThrough ?? 0), 0);

  const head = {
    cells: [
      { key: 'issue', content: 'Issue', width: 30 },
      { key: 'spec', content: 'Spec', width: 18 },
      { key: 'check', content: 'Decisions followed', width: 18 },
      { key: 'monitor', content: 'Monitor', width: 18 },
      { key: 'rules', content: 'Rules learned', width: 16 },
    ],
  };
  const table = rows.map((r) => ({
    key: r.issueKey,
    cells: [
      {
        key: 'issue',
        content: (
          <Stack space="space.050">
            <Link href={`/browse/${r.issueKey}`}>{r.issueKey}</Link>
            <Text size="small">{r.title}</Text>
          </Stack>
        ),
      },
      {
        key: 'spec',
        content: (
          <Stack space="space.050">
            <Text>{`${r.decisions} decision${r.decisions === 1 ? '' : 's'}`}</Text>
            <Text size="small">{r.unconfirmed ? `${r.unconfirmed} not confirmed · ${when(r.specCreatedAt)}` : when(r.specCreatedAt)}</Text>
          </Stack>
        ),
      },
      {
        key: 'check',
        content: !r.check ? (
          <Text size="small">Not checked</Text>
        ) : (
          <Stack space="space.050">
            <Lozenge appearance={!r.check.current ? 'default' : r.check.violated ? 'removed' : r.check.unsure ? 'moved' : 'success'}>
              {coverageText(r)}
            </Lozenge>
            {!r.check.current ? <Text size="small">Out of date</Text> : r.check.violated ? <Text size="small">{`${r.check.violated} violated`}</Text> : null}
          </Stack>
        ),
      },
      {
        key: 'monitor',
        content: !r.monitor ? (
          <Text size="small">No report</Text>
        ) : (
          <Stack space="space.050">
            {r.monitor.stopped ? <Lozenge appearance="removed">{`${r.monitor.stopped} stopped`}</Lozenge> : <Lozenge appearance="success">None stopped</Lozenge>}
            <Text size="small">{`${r.monitor.wentThrough} went through`}</Text>
          </Stack>
        ),
      },
      {
        key: 'rules',
        content: r.lessonRules.proposed + r.lessonRules.approved + r.lessonRules.disabled === 0 ? (
          <Text size="small">None</Text>
        ) : (
          <Text size="small">
            {[
              r.lessonRules.proposed ? `${r.lessonRules.proposed} to review` : '',
              r.lessonRules.approved ? `${r.lessonRules.approved} approved` : '',
              r.lessonRules.disabled ? `${r.lessonRules.disabled} turned off` : '',
            ].filter(Boolean).join(', ')}
          </Text>
        ),
      },
    ],
  }));

  return (
    <Box paddingBlock="space.200">
      <Stack space="space.300">
        <Inline space="space.150" shouldWrap>
          <Stat value={String(rows.length)} label="Issues with a spec" note={`${checked.length} checked after the build`} />
          <Stat
            value={total ? `${followed}/${total}` : '—'}
            label="Decisions followed"
            note={outOfDate ? `Leaves out ${outOfDate} out-of-date check${outOfDate === 1 ? '' : 's'} (advisory)`
              : total ? 'Across checked issues (advisory)' : 'No checks reported yet'}
          />
          <Stat value={String(stopped)} label="Changes stopped" note={`${through} checked and allowed`} />
          <Stat value={String(toReview)} label="Rules to review" note="In the To review tab" />
        </Inline>
        {!data.contextUpdatedAt ? (
          <SectionMessage appearance="information">
            <Text>This project has no project context yet. Add it in the Project context tab so questions and specs fit your codebase.</Text>
          </SectionMessage>
        ) : (
          <Text size="small">{`Project context last updated ${when(data.contextUpdatedAt)}.`}</Text>
        )}
        <Stack space="space.100">
          <Heading size="small">Issues</Heading>
          <DynamicTable head={head} rows={table} rowsPerPage={20} label="Issues built with Intent" />
        </Stack>
        <Text size="small">
          Decisions are checked by a small local model and are advisory. Monitor reports hold counts and reasons only; code
          never leaves the developer's machine.
        </Text>
      </Stack>
    </Box>
  );
};

const App = () => {
  const [rules, setRules] = useState<Rule[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [note, setNote] = useState<{ appearance: 'success' | 'information'; text: string } | null>(null);

  useEffect(() => {
    call<Rule[]>('listRules')
      .then(setRules)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const loadBaseline = async () => {
    setBusy(true);
    setError('');
    setNote(null);
    try {
      const r = await call<{ added: number; rules: Rule[] }>('loadBaseline');
      setRules(r.rules);
      setNote(r.added > 0
        ? { appearance: 'success', text: `Added ${r.added} security rules to review. Approve the ones your team wants.` }
        : { appearance: 'information', text: 'All security baseline rules are already in this project.' });
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const change = async (c: Change) => {
    setBusy(true);
    setError('');
    try {
      const updated = await call<Rule>('updateRule', c);
      setRules((rs) => rs.map((r) => (r.id === updated.id ? updated : r)));
      return true;
    } catch (e: any) {
      setError(e.message);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const newest = (a: Rule, b: Rule) => b.createdAt.localeCompare(a.createdAt);
  const proposed = rules.filter((r) => r.status === 'proposed').sort(newest);
  const approved = rules.filter((r) => r.status === 'approved').sort(newest);
  const disabled = rules.filter((r) => r.status === 'disabled').sort(newest);

  return (
    <Stack space="space.200">
      {error ? <SectionMessage appearance="error"><Text>{error}</Text></SectionMessage> : null}
      {loading ? <Spinner label="Loading Intent" /> : (
        <Tabs id="intent-rules-tabs">
          <TabList>
            <Tab>Dashboard</Tab>
            <Tab>{`To review (${proposed.length})`}</Tab>
            <Tab>{`Approved (${approved.length})`}</Tab>
            <Tab>{`Turned off (${disabled.length})`}</Tab>
            <Tab>Project context</Tab>
          </TabList>
          <TabPanel>
            <DashboardTab toReview={proposed.length} />
          </TabPanel>
          <TabPanel>
            <Box paddingBlock="space.200">
              <Stack space="space.200">
                <Text>
                  Approved rules go into the spec of every later ticket in this project. People approve rules; agents and the
                  Intent monitor can only propose them. Editing a rule sends it back for review.
                </Text>
                <Inline space="space.200" alignBlock="center" spread="space-between" shouldWrap>
                  <Text>Rules proposed from issues, by agents, by the Intent monitor or from the security baseline.</Text>
                  <Button isDisabled={busy} onClick={loadBaseline}>Load security baseline</Button>
                </Inline>
                {note ? <SectionMessage appearance={note.appearance}><Text>{note.text}</Text></SectionMessage> : null}
                <RulesTable rules={proposed} busy={busy} onChange={change}
                  empty={{ header: 'Nothing to review', description: 'New rules appear here when someone proposes one from an issue, when the Intent monitor blocks a change, or when you load the security baseline.' }} />
              </Stack>
            </Box>
          </TabPanel>
          <TabPanel>
            <Box paddingBlock="space.200">
              <RulesTable rules={approved} busy={busy} onChange={change}
                empty={{ header: 'No approved rules yet', description: 'Approve rules in To review. Approved rules are added to the spec of every later ticket.' }} />
            </Box>
          </TabPanel>
          <TabPanel>
            <Box paddingBlock="space.200">
              <RulesTable rules={disabled} busy={busy} onChange={change}
                empty={{ header: 'No rules turned off', description: 'Rules you dismiss or turn off stay here, so they are not proposed again.' }} />
            </Box>
          </TabPanel>
          <TabPanel>
            <ContextTab />
          </TabPanel>
        </Tabs>
      )}
      {busy ? <Spinner size="small" label="Saving" /> : null}
    </Stack>
  );
};

ForgeReconciler.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
