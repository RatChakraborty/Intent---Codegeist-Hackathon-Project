import React, { useEffect, useState } from 'react';
import ForgeReconciler, {
  Box,
  Button,
  Heading,
  Inline,
  Lozenge,
  SectionMessage,
  Spinner,
  Stack,
  Text,
  TextArea,
  useProductContext,
} from '@forge/react';
import { invoke } from '@forge/bridge';
import type { ProjectContext, Rule } from '../core/types';

const MAX_CONTEXT = 8000;
const STATUSES: { status: Rule['status']; title: string }[] = [
  { status: 'proposed', title: 'Proposed' },
  { status: 'approved', title: 'Approved' },
  { status: 'disabled', title: 'Disabled' },
];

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

const who = (id: string | undefined, me: string | undefined) =>
  !id ? 'unknown' : id === me ? 'you' : id === 'agent' ? 'an agent'
    : id === 'intent-monitor' ? 'the Intent monitor' : 'a teammate';

const SOURCE_LABEL: Record<string, string> = { monitor: 'monitor', baseline: 'security baseline', agent: 'agent', person: 'person' };

const ContextSection = ({ me }: { me?: string }) => {
  const [context, setContext] = useState<ProjectContext | null>(null);
  const [text, setText] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState('');

  useEffect(() => {
    call<ProjectContext | null>('getContext')
      .then((c) => {
        setContext(c);
        setText(c?.text ?? '');
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const save = async () => {
    setBusy(true);
    setError('');
    setSaved('');
    try {
      const c = await call<ProjectContext | null>('setContext', { text });
      setContext(c);
      setText(c?.text ?? '');
      setSaved(c ? 'Project context saved.' : 'Project context removed.');
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack space="space.100">
      <Heading size="medium">Project context</Heading>
      <Text>
        A short plain-text summary of this project's code: stack, main endpoints, data models, existing limits and
        conventions. Intent uses it to avoid asking about things the code already settles. Claude Code can write it with
        the save-context tool, or you can write it here. Saving an empty box removes it.
      </Text>
      {loading ? (
        <Spinner label="Loading project context" />
      ) : (
        <Stack space="space.100">
          <Text size="small">
            {context
              ? `Last changed by ${context.source === 'agent' ? 'an agent' : 'a person'} (${who(context.updatedBy, me)}) on ${new Date(context.updatedAt).toLocaleString()}.`
              : 'No project context yet.'}
          </Text>
          <TextArea
            name="project-context"
            minimumRows={8}
            isDisabled={busy}
            isInvalid={text.trim().length > MAX_CONTEXT}
            value={text}
            onChange={(e: any) => setText(e?.target?.value ?? '')}
          />
          <Inline space="space.100" alignBlock="center">
            <Button appearance="primary" onClick={save} isDisabled={busy || text.trim().length > MAX_CONTEXT}>
              Save
            </Button>
            <Text size="small">
              {text.trim().length} / {MAX_CONTEXT} characters
            </Text>
            {busy ? <Spinner size="small" label="Saving" /> : null}
          </Inline>
        </Stack>
      )}
      {saved ? (
        <SectionMessage appearance="success">
          <Text>{saved}</Text>
        </SectionMessage>
      ) : null}
      {error ? (
        <SectionMessage appearance="error">
          <Text>{error}</Text>
        </SectionMessage>
      ) : null}
    </Stack>
  );
};

const RuleItem = ({
  rule,
  me,
  busy,
  onChange,
}: {
  rule: Rule;
  me?: string;
  busy: boolean;
  onChange: (change: { id: string; action: 'approve' | 'disable' | 'edit'; text?: string }) => Promise<boolean>;
}) => {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(rule.text);

  return (
    <Box padding="space.100">
      <Stack space="space.050">
        {editing ? (
          <TextArea name={`rule-${rule.id}`} value={text} isDisabled={busy} onChange={(e: any) => setText(e?.target?.value ?? '')} />
        ) : (
          <Text>{rule.text}</Text>
        )}
        <Inline space="space.100" alignBlock="center" shouldWrap>
          <Lozenge appearance={rule.scope === 'project' ? 'inprogress' : 'new'}>{rule.scope}</Lozenge>
          {rule.source === 'monitor' || rule.source === 'baseline' ? (
            <Lozenge appearance="removed">{SOURCE_LABEL[rule.source]}</Lozenge>
          ) : null}
          <Text size="small">
            {rule.source === 'baseline' ? 'From the security baseline' : `From ${rule.sourceIssue}`}, proposed by{' '}
            {who(rule.owner, me)}
            {rule.source === 'monitor' && rule.category ? ` after it blocked a ${rule.category} change` : ''}.
            {rule.reviewedBy
              ? ` ${rule.status === 'approved' ? 'Approved' : 'Disabled'} by ${who(rule.reviewedBy, me)}${
                  rule.reviewedBy === rule.owner ? ', who is also its author' : ''
                }.`
              : ' Not reviewed yet.'}
          </Text>
        </Inline>
        <Inline space="space.100">
          {editing ? (
            <>
              <Button
                appearance="primary"
                isDisabled={busy || text.trim() === '' || text.trim().length > 300}
                onClick={async () => {
                  if (await onChange({ id: rule.id, action: 'edit', text })) setEditing(false);
                }}
              >
                Save
              </Button>
              <Button
                isDisabled={busy}
                onClick={() => {
                  setText(rule.text);
                  setEditing(false);
                }}
              >
                Cancel
              </Button>
            </>
          ) : (
            <>
              {rule.status !== 'approved' ? (
                <Button appearance="primary" isDisabled={busy} onClick={() => onChange({ id: rule.id, action: 'approve' })}>
                  Approve
                </Button>
              ) : null}
              <Button isDisabled={busy} onClick={() => setEditing(true)}>
                Edit
              </Button>
              {rule.status !== 'disabled' ? (
                <Button appearance="subtle" isDisabled={busy} onClick={() => onChange({ id: rule.id, action: 'disable' })}>
                  Disable
                </Button>
              ) : null}
            </>
          )}
        </Inline>
      </Stack>
    </Box>
  );
};

const App = () => {
  const product = useProductContext();
  const me = product?.accountId;
  const [rules, setRules] = useState<Rule[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    call<Rule[]>('listRules')
      .then(setRules)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const [baselineNote, setBaselineNote] = useState('');

  const loadBaseline = async () => {
    setBusy(true);
    setError('');
    setBaselineNote('');
    try {
      const r = await call<{ added: number; rules: Rule[] }>('loadBaseline');
      setRules(r.rules);
      setBaselineNote(
        r.added > 0
          ? `Added ${r.added} security rules as proposed. Review and approve them below.`
          : 'Every baseline rule is already in this project.',
      );
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const change = async (c: { id: string; action: 'approve' | 'disable' | 'edit'; text?: string }) => {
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

  return (
    <Stack space="space.300">
      <Stack space="space.100">
        <Heading size="large">Intent rules</Heading>
        <Text>
          Approved rules are added to the specs of later tickets in this project. Editing a rule sends it back to
          proposed. Agents can propose rules but never approve, edit or disable them.
        </Text>
        {error ? (
          <SectionMessage appearance="error">
            <Text>{error}</Text>
          </SectionMessage>
        ) : null}
        {loading ? <Spinner label="Loading rules" /> : null}
        <Inline space="space.100" alignBlock="center">
          <Button isDisabled={busy || loading} onClick={loadBaseline}>
            Load security baseline
          </Button>
          <Text size="small">Adds about a dozen common security rules as proposed. Approve the ones your team wants.</Text>
        </Inline>
        {baselineNote ? <Text size="small">{baselineNote}</Text> : null}
        {!loading && rules.length === 0 && !error ? (
          <Text>No rules yet. Propose one from the Intent panel on an issue.</Text>
        ) : null}
        {STATUSES.map(({ status, title }) => {
          const group = rules.filter((r) => r.status === status).sort((a, b) => b.createdAt.localeCompare(a.createdAt));
          if (group.length === 0) return null;
          return (
            <Stack key={status} space="space.050">
              <Heading size="small">
                {title} ({group.length})
              </Heading>
              {group.map((r) => (
                <RuleItem key={`${r.id}-${r.status}-${r.text}`} rule={r} me={me} busy={busy} onChange={change} />
              ))}
            </Stack>
          );
        })}
      </Stack>
      <ContextSection me={me} />
    </Stack>
  );
};

ForgeReconciler.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
