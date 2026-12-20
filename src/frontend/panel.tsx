import React, { useEffect, useState } from 'react';
import ForgeReconciler, {
  Box,
  Button,
  CodeBlock,
  Heading,
  Inline,
  Label,
  Lozenge,
  RadioGroup,
  SectionMessage,
  Spinner,
  Stack,
  Tab,
  TabList,
  TabPanel,
  Tabs,
  Text,
  Textfield,
} from '@forge/react';
import type { BuildRow, MonitorSummary } from '../core/build';
import { BuildReport } from './buildReport';
import { invoke } from '@forge/bridge';
import type { CheckReport, Gap, IntentSpec, Rule } from '../core/types';
import { STYLE_LABEL, type Asked, type Style } from '../core/styles';

type State = { spec?: IntentSpec; report?: CheckReport; stale: boolean };
type Draft = { choice: string; typed: string };
type Learned = { answered: number; favourite: Style };
type Report = { row: BuildRow | null; monitor: MonitorSummary | null; lessonRules: Rule[] };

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

const LOZENGE = { followed: 'success', violated: 'removed', unsure: 'default' } as const;

const SpecView = ({ spec, report, stale }: { spec: IntentSpec; report?: CheckReport; stale: boolean }) => {
  const results = new Map((report?.results ?? []).map((r) => [r.id, r]));
  return (
    <Stack space="space.100">
      <Heading size="small">Spec decisions</Heading>
      {report ? (
        <SectionMessage appearance={stale ? 'warning' : 'information'}>
          <Text>
            Advisory, reported by a developer's machine. Checked by {report.model} at{' '}
            {new Date(report.checkedAt).toLocaleString()}.
            {stale ? ' These results are out of date: they were made for a different version of the spec.' : ''}
          </Text>
        </SectionMessage>
      ) : null}
      {spec.decisions.map((d, i) => {
        const r = results.get(d.id);
        return (
          <Stack key={d.id} space="space.050">
            <Inline space="space.100" alignBlock="center" shouldWrap>
              <Text>
                {i + 1}. [{d.id}] {d.text} (from {d.source})
              </Text>
              {r ? <Lozenge appearance={stale ? 'default' : LOZENGE[r.verdict]}>{stale ? `${r.verdict} (out of date)` : r.verdict}</Lozenge> : null}
            </Inline>
            {r && r.evidence ? <Text size="small">Evidence: {r.evidence}</Text> : null}
          </Stack>
        );
      })}
      <Text weight="bold">If MCP is unavailable, save this as .intent/spec.json</Text>
      <CodeBlock language="json" text={JSON.stringify(spec, null, 2)} />
    </Stack>
  );
};

const App = () => {
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [state, setState] = useState<State>({ stale: false });
  const [gaps, setGaps] = useState<Gap[] | null>(null);
  const [applied, setApplied] = useState<Rule[]>([]);
  const [contextUpdatedAt, setContextUpdatedAt] = useState<string | undefined>(undefined);
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const [asked, setAsked] = useState<Asked[]>([]);
  const [learned, setLearned] = useState<Learned | null>(null);
  const [ruleText, setRuleText] = useState('');
  const [notice, setNotice] = useState('');
  const [feedback, setFeedback] = useState<Gap[] | null>(null);
  const [fbDrafts, setFbDrafts] = useState<Record<number, Draft>>({});
  const [build, setBuild] = useState<Report | null>(null);
  const [buildError, setBuildError] = useState('');

  const loadBuild = () => {
    setBuildError('');
    call<Report>('getBuildReport')
      .then(setBuild)
      .catch((e) => setBuildError(e.message));
  };

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError('');
    setNotice('');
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
    loadBuild();
  }, []);

  const onFindGaps = () =>
    run(async () => {
      const r = await call<{ gaps: Gap[]; applied: Rule[]; contextUpdatedAt?: string; asked?: Asked[]; learned?: Learned }>(
        'findGaps',
      );
      setGaps(r.gaps);
      setAsked(Array.isArray(r.asked) && r.asked.length === r.gaps.length ? r.asked : []);
      setLearned(r.learned ?? null);
      setApplied(r.applied);
      setContextUpdatedAt(r.contextUpdatedAt);
      setDrafts({});
    });

  const onBuildSpec = () =>
    run(async () => {
      // A question nobody answered uses its recommended option, marked as not confirmed (ADDENDUM-2 3.2).
      const answers = (gaps ?? [])
        .map((g, i) => {
          const chosen = answerOf(drafts[i]);
          if (chosen !== '') return { question: g.question, answer: chosen };
          const fallback = g.options[g.recommended] ?? g.options[0] ?? '';
          return { question: g.question, answer: fallback, confirmed: false };
        })
        .filter((a) => a.answer !== '');
      // How each styled question was answered, so the style model learns (src/core/styles.ts).
      const how = (gaps ?? []).flatMap((g, i) => {
        const a = asked[i];
        if (!a) return [];
        const d = drafts[i];
        const response = d && d.typed.trim() !== '' ? 'typed' : d && d.choice !== '' ? 'picked' : 'none';
        return [{ question: g.question, style: a.style, type: a.type, response }];
      });
      const spec = await call<IntentSpec>('saveSpec', { answers, ruleIds: applied.map((r) => r.id), asked: how });
      setState((s) => ({ ...s, spec, stale: !!s.report && s.report.specCreatedAt !== spec.createdAt }));
      setGaps(null);
    });

  const onReview = () =>
    run(async () => {
      const r = await call<{ questions: Gap[] }>('feedbackQuestions');
      setFeedback(r.questions);
      setFbDrafts({});
    });

  const setFbDraft = (i: number, change: Partial<Draft>) =>
    setFbDrafts((d) => ({ ...d, [i]: { ...(d[i] ?? { choice: '', typed: '' }), ...change } }));

  const proposeRule = (text: string) =>
    run(async () => {
      const r = await call<{ proposed: boolean; rule?: Rule }>('proposeRule', { text });
      setNotice(
        r.proposed
          ? `Proposed a ${r.rule?.scope ?? 'project'} rule. Approve it on the Intent page of this project.`
          : 'This reads as a choice for this ticket only, so no rule was proposed.',
      );
      if (r.proposed) setRuleText('');
    });

  const setDraft = (i: number, change: Partial<Draft>) =>
    setDrafts((d) => ({ ...d, [i]: { ...(d[i] ?? { choice: '', typed: '' }), ...change } }));

  if (loading) return <Spinner label="Loading Intent" />;

  const nothingOpen = gaps !== null && gaps.length === 0 && applied.length === 0;

  const specTab = (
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

      {gaps !== null ? (
        <Text size="small">
          {contextUpdatedAt
            ? `Project context last updated ${new Date(contextUpdatedAt).toLocaleString()}.`
            : 'This project has no project context yet. Add one on the Intent page, or ask Claude Code to save it.'}
        </Text>
      ) : null}

      {nothingOpen ? (
        <SectionMessage appearance="success">
          <Text>Nothing important is open in this ticket.</Text>
        </SectionMessage>
      ) : null}

      {gaps && !nothingOpen ? (
        <Stack space="space.200">
          {learned ? (
            <Text size="small">
              {learned.answered === 0
                ? 'Each question is put in the style people answer best, starting from what worked for most people. It adapts to how you answer.'
                : `Each question is put in the style you answer best, learned from your ${learned.answered} answers. Working best for you so far: ${STYLE_LABEL[learned.favourite]}.`}
            </Text>
          ) : null}
          {gaps.map((g, i) => {
            const a = asked[i];
            const textFirst = a?.style === 'open' || a?.style === 'scenario';
            const radio = (
                <RadioGroup
                  name={`gap-${i}`}
                  isDisabled={busy}
                  value={drafts[i]?.choice ?? ''}
                  options={g.options.map((o, j) => ({
                    name: `gap-${i}`,
                    value: o,
                    label: j === g.recommended ? `${o} (Recommended)` : o,
                  }))}
                  onChange={(e: any) => setDraft(i, { choice: e?.target?.value ?? '' })}
                />
            );
            const typed = (
                <Textfield
                  name={`gap-${i}-other`}
                  placeholder={textFirst ? 'Your answer' : 'A different answer'}
                  isDisabled={busy}
                  value={drafts[i]?.typed ?? ''}
                  onChange={(e: any) => setDraft(i, { typed: e?.target?.value ?? '' })}
                />
            );
            return (
            <Box key={`${i}-${g.question}`}>
              <Stack space="space.050">
                <Inline space="space.100" alignBlock="center" shouldWrap>
                  <Heading size="xsmall">{a ? a.prompt : g.question}</Heading>
                  {a ? <Lozenge>{STYLE_LABEL[a.style]}</Lozenge> : null}
                </Inline>
                {a && a.prompt !== g.question ? <Text size="small">Decision: {g.question}</Text> : null}
                {g.why ? <Text size="small">{g.why}</Text> : null}
                {answerOf(drafts[i]) === '' ? (
                  <Text size="small">Not answered: the spec will use the recommended option, marked as not confirmed.</Text>
                ) : null}
                {textFirst ? (
                  <Stack space="space.050">
                    {typed}
                    <Text size="small">Or pick one:</Text>
                    {radio}
                  </Stack>
                ) : (
                  <Stack space="space.050">
                    {radio}
                    {typed}
                  </Stack>
                )}
                {answerOf(drafts[i]) ? (
                  <Button
                    appearance="subtle"
                    isDisabled={busy}
                    onClick={() => proposeRule(`${g.question.replace(/[?\s]+$/, '')}: ${answerOf(drafts[i])}`)}
                  >
                    As rule
                  </Button>
                ) : null}
              </Stack>
            </Box>
            );
          })}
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

      {state.spec ? <SpecView spec={state.spec} report={state.report} stale={state.stale} /> : null}

      {state.spec && state.report && !state.stale ? (
        <Stack space="space.100">
          <Inline space="space.100" alignBlock="center">
            <Button onClick={onReview} isDisabled={busy}>
              Review
            </Button>
            <Text size="small">Questions about what went wrong, so the next ticket avoids it.</Text>
          </Inline>
          {feedback !== null && feedback.length === 0 ? (
            <SectionMessage appearance="success">
              <Text>Every decision was followed and nothing was blocked. Nothing to review.</Text>
            </SectionMessage>
          ) : null}
          {(feedback ?? []).map((q, i) => (
            <Box key={`fb-${i}-${q.question}`}>
              <Stack space="space.050">
                <Heading size="xsmall">{q.question}</Heading>
                {q.why ? <Text size="small">{q.why}</Text> : null}
                <RadioGroup
                  name={`fb-${i}`}
                  isDisabled={busy}
                  value={fbDrafts[i]?.choice ?? ''}
                  options={q.options.map((o, j) => ({
                    name: `fb-${i}`,
                    value: o,
                    label: j === q.recommended ? `${o} (Recommended)` : o,
                  }))}
                  onChange={(e: any) => setFbDraft(i, { choice: e?.target?.value ?? '' })}
                />
                <Textfield
                  name={`fb-${i}-other`}
                  placeholder="A different answer"
                  isDisabled={busy}
                  value={fbDrafts[i]?.typed ?? ''}
                  onChange={(e: any) => setFbDraft(i, { typed: e?.target?.value ?? '' })}
                />
                {answerOf(fbDrafts[i]) ? (
                  <Button
                    appearance="subtle"
                    isDisabled={busy}
                    onClick={() => proposeRule(`${q.question.replace(/[?\s]+$/, '')}: ${answerOf(fbDrafts[i])}`)}
                  >
                    Propose as rule
                  </Button>
                ) : null}
              </Stack>
            </Box>
          ))}
        </Stack>
      ) : null}

      {notice ? (
        <SectionMessage appearance="information">
          <Text>{notice}</Text>
        </SectionMessage>
      ) : null}
      <Stack space="space.050">
        <Label labelFor="propose-rule">Propose a rule</Label>
        <Inline space="space.100" alignBlock="center">
          <Textfield
            id="propose-rule"
            name="propose-rule"
            placeholder="A convention to follow on future tickets"
            maxLength={300}
            isDisabled={busy}
            value={ruleText}
            onChange={(e: any) => setRuleText(e?.target?.value ?? '')}
          />
          <Button isDisabled={busy || ruleText.trim() === ''} onClick={() => proposeRule(ruleText.trim())}>
            Propose
          </Button>
        </Inline>
      </Stack>
    </Stack>
  );

  return (
    <Tabs id="intent-panel" onChange={(i: number) => (i === 1 ? loadBuild() : undefined)}>
      <TabList>
        <Tab>Spec</Tab>
        <Tab>Build report</Tab>
      </TabList>
      <TabPanel>
        <Box paddingBlockStart="space.200">{specTab}</Box>
      </TabPanel>
      <TabPanel>
        <Box paddingBlockStart="space.200">
          {buildError ? (
            <SectionMessage appearance="error">
              <Text>{buildError}</Text>
            </SectionMessage>
          ) : build === null ? (
            <Spinner label="Loading build report" />
          ) : (
            <BuildReport
              row={build.row}
              monitor={build.monitor}
              lessonRules={build.lessonRules}
              spec={state.spec}
              report={state.report}
            />
          )}
        </Box>
      </TabPanel>
    </Tabs>
  );
};

ForgeReconciler.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
