import React, { useEffect, useState } from 'react';
import ForgeReconciler, {
  Box,
  Button,
  CodeBlock,
  Heading,
  Inline,
  Label,
  RadioGroup,
  SectionMessage,
  Spinner,
  Stack,
  Text,
  Textfield,
} from '@forge/react';
import { invoke } from '@forge/bridge';
import type { CheckReport, Gap, IntentSpec, Rule } from '../core/types';

type State = { spec?: IntentSpec; report?: CheckReport; stale: boolean };
type Draft = { choice: string; typed: string };

/** Calls a resolver and turns an `{ error }` result into a thrown error with a readable message. */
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

const answerOf = (d: Draft | undefined) => (d ? (d.typed.trim() !== '' ? d.typed.trim() : d.choice) : '');

const SpecView = ({ spec }: { spec: IntentSpec }) => (
  <Stack space="space.100">
    <Heading size="small">Spec decisions</Heading>
    {spec.decisions.map((d, i) => (
      <Text key={d.id}>
        {i + 1}. [{d.id}] {d.text} (from {d.source})
      </Text>
    ))}
    <Label labelFor="spec-json">If MCP is unavailable, save this as .intent/spec.json</Label>
    <CodeBlock language="json" text={JSON.stringify(spec, null, 2)} />
  </Stack>
);

const App = () => {
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [state, setState] = useState<State>({ stale: false });
  const [gaps, setGaps] = useState<Gap[] | null>(null);
  const [applied, setApplied] = useState<Rule[]>([]);
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError('');
    try {
      await fn();
    } catch (e: any) {
      setError(e?.message ?? String(e));
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    call<State>('getState')
      .then(setState)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const onFindGaps = () =>
    run(async () => {
      const r = await call<{ gaps: Gap[]; applied: Rule[] }>('findGaps');
      setGaps(r.gaps);
      setApplied(r.applied);
      setDrafts({});
    });

  const onBuildSpec = () =>
    run(async () => {
      const answers = (gaps ?? [])
        .map((g, i) => ({ question: g.question, answer: answerOf(drafts[i]) }))
        .filter((a) => a.answer !== '');
      const spec = await call<IntentSpec>('saveSpec', { answers, ruleIds: applied.map((r) => r.id) });
      setState((s) => ({ ...s, spec, stale: !!s.report }));
      setGaps(null);
    });

  const setDraft = (i: number, change: Partial<Draft>) =>
    setDrafts((d) => ({ ...d, [i]: { ...(d[i] ?? { choice: '', typed: '' }), ...change } }));

  if (loading) return <Spinner label="Loading Intent" />;

  const nothingOpen = gaps !== null && gaps.length === 0 && applied.length === 0;

  return (
    <Stack space="space.200">
      {error ? (
        <SectionMessage appearance="error">
          <Text>{error}</Text>
        </SectionMessage>
      ) : null}

      <Inline space="space.100" alignBlock="center">
        <Button appearance="primary" onClick={onFindGaps} isDisabled={busy}>
          Find gaps
        </Button>
        {busy ? <Spinner size="small" label="Working" /> : null}
      </Inline>

      {nothingOpen ? (
        <SectionMessage appearance="success">
          <Text>Nothing important is open in this ticket.</Text>
        </SectionMessage>
      ) : null}

      {gaps && !nothingOpen ? (
        <Stack space="space.200">
          {gaps.map((g, i) => (
            <Box key={`${i}-${g.question}`}>
              <Stack space="space.050">
                <Heading size="xsmall">{g.question}</Heading>
                {g.why ? <Text size="small">{g.why}</Text> : null}
                <RadioGroup
                  name={`gap-${i}`}
                  isDisabled={busy}
                  value={drafts[i]?.choice ?? ''}
                  options={g.options.map((o) => ({ name: `gap-${i}`, value: o, label: o }))}
                  onChange={(e: any) => setDraft(i, { choice: e?.target?.value ?? '' })}
                />
                <Textfield
                  name={`gap-${i}-other`}
                  placeholder="A different answer"
                  isDisabled={busy}
                  value={drafts[i]?.typed ?? ''}
                  onChange={(e: any) => setDraft(i, { typed: e?.target?.value ?? '' })}
                />
              </Stack>
            </Box>
          ))}
          {applied.length > 0 ? (
            <Stack space="space.050">
              <Heading size="xsmall">Team rules that apply</Heading>
              {applied.map((r) => (
                <Text key={r.id}>
                  {r.text} (from {r.sourceIssue})
                </Text>
              ))}
            </Stack>
          ) : null}
          <Button onClick={onBuildSpec} isDisabled={busy}>
            Build spec
          </Button>
        </Stack>
      ) : null}

      {state.spec ? <SpecView spec={state.spec} /> : null}
    </Stack>
  );
};

ForgeReconciler.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
