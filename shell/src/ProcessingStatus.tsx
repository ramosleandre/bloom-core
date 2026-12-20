import { useEffect } from 'react';
import { invoke, isTauri } from '@tauri-apps/api/core';
import type { BridgeState } from './contracts.generated';
import { shortcutLabel } from './native';

export function processingLabel(state: BridgeState): string {
  if (state.phase === 'starting') return 'Reading context…';
  return (
    (
      {
        'reply.draft': 'Drafting your reply…',
        'text.summarize': 'Preparing your summary…',
        'text.translate': 'Translating…',
        'notes.save': 'Preparing your note…',
        'calendar.add_event': 'Preparing your event…',
        'study.explain': 'Preparing your guided reading…',
        'study.sheet': 'Preparing your revision sheet…',
        'study.quiz': 'Preparing your quiz…',
      } as Record<string, string>
    )[state.action_id ?? ''] ?? 'Preparing your action…'
  );
}

export function ProcessingStatus({
  state,
  follow = false,
}: {
  state: BridgeState;
  follow?: boolean;
}) {
  useEffect(() => {
    if (!follow || !isTauri()) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const move = async () => {
      try {
        await invoke('move_progress');
      } catch {
        /* Main controller reports native failures. */
      }
      if (!stopped) timer = setTimeout(move, 66);
    };
    void move();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [follow]);
  return (
    <div className={follow ? 'cursor-progress' : 'processing-status'} role="status">
      <span className="processing-spinner" aria-hidden="true" />
      <div>
        <strong>{processingLabel(state)}</strong>
        <small>{shortcutLabel} for controls</small>
      </div>
    </div>
  );
}
