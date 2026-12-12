import React, { useState } from 'react';
import ForgeReconciler, { Button, SectionMessage, Stack, Text } from '@forge/react';
import { invoke } from '@forge/bridge';

// TEMPORARY (phase 0): a button that makes one small model call. Replaced in phase 1.
const App = () => {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string>('');
  const [error, setError] = useState<string>('');
  const run = async () => {
    setBusy(true); setError(''); setResult('');
    try {
      const r: any = await invoke('modelCheck');
      if (r?.error) setError(r.error);
      else setResult(`Model replied "${r.reply}". Available models: ${r.models.join(', ') || 'unknown'}`);
    } catch (e: any) {
      setError(e?.message ?? String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Stack space="space.100">
      <Button onClick={run} isDisabled={busy}>{busy ? 'Checking…' : 'Check model'}</Button>
      {result ? <Text>{result}</Text> : null}
      {error ? <SectionMessage appearance="error"><Text>{error}</Text></SectionMessage> : null}
    </Stack>
  );
};

ForgeReconciler.render(<React.StrictMode><App /></React.StrictMode>);
