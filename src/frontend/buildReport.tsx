import React from 'react';
import { Box, DynamicTable, EmptyState, Heading, Inline, Lozenge, SectionMessage, Stack, Text, xcss } from '@forge/react';
import type { BuildRow, MonitorSummary } from '../core/build';
import type { CheckReport, IntentSpec, Rule } from '../core/types';

/** "19 Dec, 09:23", or "" when the value is not a date. */
export function when(iso: string | undefined | null): string {
  const d = iso ? new Date(iso) : null;
  if (!d || Number.isNaN(d.getTime())) return '';
  return d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

const card = xcss({
  backgroundColor: 'color.background.neutral',
  borderRadius: 'border.radius.200',
  padding: 'space.150',
  minWidth: '140px',
});

export const Stat = ({ value, label, note }: { value: string; label: string; note?: string }) => (
  <Box xcss={card}>
    <Stack space="space.050">
      <Heading size="large">{value}</Heading>
      <Text weight="bold">{label}</Text>
      {note ? <Text size="small">{note}</Text> : null}
    </Stack>
  </Box>
);

export const coverageText = (row: BuildRow) =>
  !row.check ? 'Not checked' : `${row.check.followed}/${row.check.total}`;

export const coverageNote = (row: BuildRow) =>
  !row.check
    ? 'No check has been reported yet'
    : !row.check.current
      ? 'Out of date: checked against an older spec'
      : row.check.violated > 0
        ? `${row.check.violated} violated, ${row.check.unsure} unsure`
        : row.check.unsure > 0
          ? `${row.check.unsure} unsure: a person should look`
          : 'Every decision followed';

const VERDICT = { followed: 'success', violated: 'removed', unsure: 'default' } as const;
const STATUS_LABEL = { proposed: 'To review', approved: 'Approved', disabled: 'Turned off' } as const;
const STATUS_LOOK = { proposed: 'new', approved: 'success', disabled: 'default' } as const;

const Blocked = ({ monitor }: { monitor: MonitorSummary }) => {
  if (monitor.blocked.length === 0) {
    return (
      <SectionMessage appearance="success">
        <Text>The Monitor checked every change in this build and stopped none.</Text>
      </SectionMessage>
    );
  }
  const head = {
    cells: [
      { key: 'when', content: 'When', width: 12 },
      { key: 'change', content: 'Change', width: 20 },
      { key: 'why', content: 'Why it was stopped', width: 38 },
      { key: 'alt', content: 'Safe alternative given to Claude', width: 30 },
    ],
  };
  const rows = [...monitor.blocked].reverse().map((b, i) => ({
    key: `${b.ts}-${i}`,
    cells: [
      { key: 'when', content: <Text size="small">{when(b.ts)}</Text> },
      { key: 'change', content: <Text>{b.tool === 'Bash' ? 'Shell command' : `${b.tool} ${b.file}`}</Text> },
      {
        key: 'why',
        content:
          b.outcome === 'unchecked' ? (
            <Stack space="space.050">
              <Lozenge>Not checked in time</Lozenge>
              <Text size="small">
                {b.failure === 'unavailable'
                  ? 'The local model was not running, so the change was blocked to be safe.'
                  : b.failure === 'unusable'
                    ? 'The local model gave an unusable answer, so the change was blocked to be safe.'
                    : 'The check took too long, so the change was blocked to be safe.'}
              </Text>
            </Stack>
          ) : (
            <Stack space="space.050">
              <Inline space="space.050">
                <Lozenge appearance="removed">{b.category || 'blocked'}</Lozenge>
                {b.cwe ? <Lozenge>{b.cwe}</Lozenge> : null}
              </Inline>
              <Text size="small">{b.reason}</Text>
            </Stack>
          ),
      },
      {
        key: 'alt',
        content: (
          <Text size="small">
            {b.outcome === 'unchecked' ? 'Retry in smaller steps, or start the local model.' : b.alternative || '—'}
          </Text>
        ),
      },
    ],
  }));
  return <DynamicTable head={head} rows={rows} rowsPerPage={10} label="Changes the Monitor stopped" />;
};

export const BuildReport = ({
  row, monitor, lessonRules, spec, report,
}: {
  row: BuildRow | null; monitor: MonitorSummary | null; lessonRules: Rule[]; spec?: IntentSpec; report?: CheckReport;
}) => {
  if (!row) {
    return (
      <EmptyState
        header="No build yet"
        description="Find gaps and build a spec on the Spec tab. When Claude Code builds this issue with the Intent checker installed, its report appears here."
      />
    );
  }
  const results = new Map((report?.results ?? []).map((r) => [r.id, r]));
  const learned = lessonRules.filter((r) => r.status !== 'disabled').length;

  return (
    <Stack space="space.300">
      <Inline space="space.150" shouldWrap>
        <Stat value={coverageText(row)} label="Decisions followed" note={coverageNote(row)} />
        <Stat
          value={monitor ? String(row.monitor?.stopped ?? 0) : '—'}
          label="Stopped"
          note={monitor ? 'Unsafe or unchecked changes blocked' : 'No Monitor report yet'}
        />
        <Stat
          value={monitor ? String(row.monitor?.wentThrough ?? 0) : '—'}
          label="Went through"
          note={monitor ? `Checked and allowed; ${row.monitor?.quickPassed ?? 0} read-only passed without a check` : 'No Monitor report yet'}
        />
        <Stat value={String(learned)} label="Rules learned" note={learned ? 'From the Monitor, for your team to review' : 'None from this build'} />
      </Inline>

      <Stack space="space.100">
        <Heading size="small">What the Monitor stopped</Heading>
        {monitor ? (
          <Blocked monitor={monitor} />
        ) : (
          <Text>No Monitor report yet. It is sent when Claude Code finishes a build with the Intent checker installed.</Text>
        )}
      </Stack>

      {spec ? (
        <Stack space="space.100">
          <Heading size="small">Was the spec met?</Heading>
          {report ? (
            <Text size="small">
              Advisory: checked by a small local model ({report.model}) on {when(report.checkedAt)}.
              {row.check && !row.check.current ? ' These results are for an older version of the spec.' : ''} A person should still review the code.
            </Text>
          ) : null}
          <DynamicTable
            label="Decisions and verdicts"
            head={{
              cells: [
                { key: 'd', content: 'Decision', width: 55 },
                { key: 'v', content: 'Verdict', width: 12 },
                { key: 'e', content: 'Evidence', width: 33 },
              ],
            }}
            rows={spec.decisions.map((d) => {
              const r = results.get(d.id);
              return {
                key: d.id,
                cells: [
                  { key: 'd', content: <Text>{d.text}</Text> },
                  {
                    key: 'v',
                    content: r ? (
                      <Lozenge appearance={row.check?.current ? VERDICT[r.verdict] : 'default'}>{r.verdict}</Lozenge>
                    ) : (
                      <Text size="small">Not checked</Text>
                    ),
                  },
                  { key: 'e', content: <Text size="small">{r?.evidence || ''}</Text> },
                ],
              };
            })}
          />
        </Stack>
      ) : null}

      <Stack space="space.100">
        <Heading size="small">Rules learned from this build</Heading>
        {lessonRules.length === 0 ? (
          <Text>None. When the Monitor stops a change, its lesson is proposed here for your team.</Text>
        ) : (
          lessonRules.map((r) => (
            <Inline key={r.id} space="space.100" alignBlock="center" shouldWrap>
              <Lozenge appearance={STATUS_LOOK[r.status]}>{STATUS_LABEL[r.status]}</Lozenge>
              <Text>{r.text}</Text>
            </Inline>
          ))
        )}
        {lessonRules.some((r) => r.status === 'proposed') ? (
          <Text size="small">Approve or dismiss them on the Intent page of this project.</Text>
        ) : null}
      </Stack>

      {monitor ? (
        <Text size="small">
          Monitor {monitor.model}: {monitor.sessions} session{monitor.sessions === 1 ? '' : 's'}, last activity {when(monitor.lastAt)}
          {monitor.p50Seconds !== null ? `, typical check ${monitor.p50Seconds} s` : ''}. The report holds counts and reasons only; code never
          leaves the developer's machine.
        </Text>
      ) : null}
    </Stack>
  );
};
