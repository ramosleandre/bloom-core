import { useEffect, useRef } from 'react';
import { invoke } from '@tauri-apps/api/core';
import type { BridgeState } from './contracts.generated';

type Callbacks = { open: (id: string) => Promise<void>; fail: (message: string) => void };

// One controller in the main webview; native calls are ordered and obsolete work is skipped.
export function useExecutionFlow(
  state: BridgeState,
  connected: boolean,
  enabled: boolean,
  callbacks: Callbacks,
) {
  const latest = useRef(callbacks);
  latest.current = callbacks;
  const queue = useRef(Promise.resolve());
  const version = useRef(0);
  const shown = useRef(new Set<string>());
  const active = useRef<string | null>(null);
  const record = state.executions.find((item) => item.execution_id === state.execution_id);
  const run = state.history.find((item) => item.run_id === record?.run_id);
  const question = state.question?.request_id;
  const approval = state.approval?.run_id;
  const status = run?.status;
  const error = record?.error;

  useEffect(() => {
    if (!enabled) return;
    const generation = ++version.current;
    if (connected) active.current = state.phase === 'idle' ? null : state.execution_id;
    const interrupted = !connected && active.current === state.execution_id && !!state.execution_id;
    const processing = connected && ['starting', 'preparing'].includes(state.phase);
    const runTask = () => {
      queue.current = queue.current
        .catch(() => {})
        .then(async () => {
          if (generation !== version.current) return;
          const hide = () => invoke('hide_pie', { approval: false });
          if (processing) {
            await invoke('show_progress');
            return;
          }
          if (connected && state.phase === 'choice') {
            if (state.execution_id)
              await invoke('hide_execution', { executionId: state.execution_id });
            if (generation !== version.current) return;
            const anchored = await invoke<boolean>('show_pie');
            if (!anchored)
              latest.current.fail('Global cursor positioning is unavailable on this desktop.');
            return;
          }
          await hide();
          if (generation !== version.current) return;
          const key = interrupted
            ? `connection:${state.execution_id}`
            : state.phase === 'question'
              ? `question:${question}`
              : state.phase === 'approval'
                ? `approval:${approval}`
                : state.phase === 'idle' && (status === 'done' || status === 'failed' || error)
                  ? `result:${state.execution_id}`
                  : null;
          if ((connected || interrupted) && key && state.execution_id && !shown.current.has(key)) {
            shown.current.add(key);
            if (shown.current.size > 200)
              shown.current.delete(shown.current.values().next().value!);
            await latest.current.open(state.execution_id);
          }
        })
        .catch((error: unknown) => {
          if (generation === version.current) {
            void invoke('hide_pie', { approval: false }).catch(() => {});
            latest.current.fail(String(error));
          }
        });
    };
    // Brief operations finish without a flash; stop a question window immediately on answer.
    if (processing && state.execution_id) {
      queue.current = queue.current
        .catch(() => {})
        .then(async () => {
          if (generation === version.current) {
            await invoke('hide_execution', { executionId: state.execution_id });
            if (generation === version.current) await invoke('hide_pie', { approval: false });
          }
        })
        .catch(() => {});
    }
    const timer = processing ? setTimeout(runTask, 180) : undefined;
    if (!processing) runTask();
    return () => {
      clearTimeout(timer);
      ++version.current;
    };
  }, [enabled, connected, state.phase, state.execution_id, question, approval, status, error]);

  useEffect(
    () => () => {
      if (enabled) void invoke('hide_pie', { approval: false }).catch(() => {});
    },
    [enabled],
  );
}
