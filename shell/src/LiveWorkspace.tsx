import { useEffect, useState } from 'react';
import type { BridgeState } from './contracts.generated';
import { ResultPanel, actionLabel, actions, resultOf } from './ResultPanel';

type Start = (input?: { text?: string; file_path?: string; action_id?: string }) => void;
export function LiveWorkspace({ state, start }: { state: BridgeState; start: Start }) {
  const [text, setText] = useState('');
  const [path, setPath] = useState('');
  const busy = state.phase !== 'idle';
  useEffect(() => {
    if (state.phase === 'starting' && !state.action_id) {
      setText('');
      setPath('');
    }
  }, [state.execution_id]);
  return (
    <section className="live-workspace" aria-label="Manual context and actions">
      <details className="context-input">
        <summary>Use specific text or a local document</summary>
        <div className="context-fields">
          <p>
            {!text.trim() && !path.trim() && state.observation?.selected_text
              ? `With no new input, actions reuse: ${state.observation.window_title || 'your last captured context'}.`
              : 'Provide text or a document, then choose an action.'}
          </p>
          <label>
            Text
            <textarea
              aria-label="Context text"
              maxLength={48000}
              value={text}
              onChange={(event) => {
                setText(event.target.value);
                if (event.target.value.trim()) setPath('');
              }}
              placeholder="Paste a passage or message"
            />
          </label>
          <label>
            Local file path (.txt, .md, .pdf)
            <input
              aria-label="Document path"
              value={path}
              onChange={(event) => {
                setPath(event.target.value);
                if (event.target.value.trim()) setText('');
              }}
              placeholder="/home/you/Documents/course.pdf"
            />
          </label>
          <button
            className="button secondary"
            disabled={busy || (!text.trim() && !path.trim())}
            onClick={() => start(path.trim() ? { file_path: path.trim() } : { text })}
          >
            Use this context
          </button>
          <h2>Choose an action</h2>
          <div className="live-actions" aria-label="Available actions">
            {actions.map(([id, label]) => (
              <button
                key={id}
                className="button secondary"
                disabled={busy}
                onClick={() =>
                  start({
                    ...(path.trim()
                      ? { file_path: path.trim() }
                      : { text: text.trim() || state.observation?.selected_text || undefined }),
                    action_id: id,
                  })
                }
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </details>
    </section>
  );
}

export function LiveResults({ state, start }: { state: BridgeState; start: Start }) {
  const [selectedRun, setSelectedRun] = useState<string | null>(null);
  const run = state.history.find((item) => item.run_id === selectedRun) ?? state.history[0];
  useEffect(() => {
    setSelectedRun(null);
  }, [state.history[0]?.run_id]);
  if (!run) return null;
  return (
    <section className="live-workspace" aria-label="Recent results">
      <details className="workspace-results" open={state.phase === 'idle' && !!state.execution_id}>
        <summary>Recent results</summary>
        {state.history.filter((item) => resultOf(item.result?.detail)).length > 1 && (
          <label>
            Previous results
            <select
              aria-label="Previous results"
              value={run?.run_id ?? ''}
              onChange={(event) => setSelectedRun(event.target.value)}
            >
              {state.history
                .filter((item) => resultOf(item.result?.detail))
                .map((item) => (
                  <option key={item.run_id} value={item.run_id}>
                    {actionLabel(item.chosen?.action_id)} ·{' '}
                    {new Date(item.trigger.at).toLocaleString()}
                  </option>
                ))}
            </select>
          </label>
        )}
        <ResultPanel
          key={run.run_id}
          run={run}
          busy={state.phase !== 'idle'}
          save={(content) => start({ text: content, action_id: 'notes.save' })}
        />
      </details>
    </section>
  );
}
