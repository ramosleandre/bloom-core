import { useEffect, useState } from 'react';
import type { BridgeState, StartCommand } from './contracts.generated';
import { ProcessingStatus } from './ProcessingStatus';
import { ApprovalPanel } from './ApprovalPanel';
import { ResultPanel, actionLabel, actions } from './ResultPanel';

export function ExecutionView({
  state,
  executionId,
  answer,
  approve,
  cancel,
  save,
  reuse,
  retry,
}: {
  state: BridgeState;
  executionId: string;
  answer: (requestId: string, text: string) => void;
  approve: (verdict: 'approve' | 'reject', text?: string) => void;
  cancel: () => void;
  save: (text: string) => void;
  reuse: (actionId: string, text: string) => void;
  retry: (input: Partial<StartCommand>) => void;
}) {
  const [response, setResponse] = useState('');
  const [submitted, setSubmitted] = useState(false);
  const record = state.executions.find((item) => item.execution_id === executionId);
  const current = state.execution_id === executionId;
  const active = current && state.phase !== 'idle';
  const run = state.history.find(
    (item) => item.run_id === record?.run_id || (!record && item.run_id === executionId),
  );
  const observation = current ? state.observation : record?.observation;
  const source = current ? state.context_source : record?.context_source;
  const warning = current ? state.context_warning : record?.context_warning;
  const action = current ? state.action_id : (record?.action_id ?? run?.chosen?.action_id);
  const question = active ? state.question : null;
  useEffect(() => {
    setResponse('');
    setSubmitted(false);
  }, [question?.request_id]);
  const respond = (text: string) => {
    if (!question || submitted) return;
    setSubmitted(true);
    answer(question.request_id, text);
  };
  if (active && ['starting', 'preparing'].includes(state.phase))
    return (
      <article className="execution-view execution-controls">
        <h1>{actionLabel(action)}</h1>
        <ProcessingStatus state={state} />
        <p>Bloom will open the result when it is ready. You can keep working.</p>
        <button className="button secondary execution-cancel" onClick={cancel}>
          Cancel current action
        </button>
      </article>
    );
  return (
    <article className="execution-view">
      <header className="execution-heading">
        <h1>{actionLabel(action)}</h1>
      </header>
      {observation && (
        <details className="context-preview">
          <summary>{source ?? 'Captured context'}</summary>
          <p>{observation.window_title}</p>
          {observation.url && <p className="context-url">{observation.url}</p>}
          <pre>{observation.selected_text}</pre>
        </details>
      )}
      {warning && (
        <p className="context-warning" role="status">
          {warning}
        </p>
      )}
      {question && (
        <form
          className="question-panel"
          onSubmit={(event) => {
            event.preventDefault();
            if (response.trim()) respond(response.trim());
          }}
        >
          <h2>{question.prompt}</h2>
          <div className="live-actions">
            {question.options.map((option) => (
              <button
                type="button"
                className="button secondary"
                key={option}
                disabled={submitted}
                onClick={() => respond(option)}
              >
                {option}
              </button>
            ))}
          </div>
          <label>
            {question.options.length ? 'Or enter your answer' : 'Your answer'}
            {question.options.length ? (
              <input
                aria-label="Your answer"
                value={response}
                maxLength={48000}
                onChange={(event) => setResponse(event.target.value)}
                autoFocus
                disabled={submitted}
              />
            ) : (
              <textarea
                aria-label="Your answer"
                value={response}
                maxLength={48000}
                onChange={(event) => setResponse(event.target.value)}
                autoFocus
                disabled={submitted}
              />
            )}
          </label>
          <button className="button primary" disabled={submitted || !response.trim()}>
            Continue
          </button>
        </form>
      )}
      {active && state.phase === 'approval' && state.approval && (
        <section aria-label="Review action">
          <h2>Review before saving</h2>
          <ApprovalPanel
            key={state.approval.run_id}
            request={state.approval}
            live
            onRespond={approve}
          />
        </section>
      )}
      {active && !question && state.phase !== 'approval' && (
        <div className="execution-progress" role="status">
          <span className="status-dot online" />{' '}
          {state.phase === 'choice' ? 'Choose an action in the pie menu.' : 'Preparing locally…'}
          <p>
            The local model may take a moment. You can close this window and reopen it from
            Activity.
          </p>
        </div>
      )}
      {active && (
        <button className="button secondary execution-cancel" onClick={cancel}>
          Cancel current action
        </button>
      )}
      {!active && run && (
        <ResultPanel
          key={run.run_id}
          run={run}
          busy={state.phase !== 'idle'}
          save={save}
          heading={false}
        />
      )}
      {!active && observation?.selected_text && (
        <details className="followup-actions">
          <summary>Another action on this context</summary>
          <div className="live-actions">
            {actions.map(([id, label]) => (
              <button
                key={id}
                className="button secondary"
                disabled={state.phase !== 'idle'}
                onClick={() => reuse(id, observation.selected_text!)}
              >
                {label}
              </button>
            ))}
          </div>
        </details>
      )}
      {!active && record?.error && <p role="alert">{record.error}</p>}
      {!active && (run?.status === 'failed' || record?.error) && (
        <button
          className="button primary"
          disabled={state.phase !== 'idle'}
          onClick={() =>
            retry({
              ...record?.request,
              text: observation?.selected_text || record?.request?.text || null,
              file_path: observation?.selected_text ? null : (record?.request?.file_path ?? null),
              action_id: action ?? record?.request?.action_id ?? null,
            })
          }
        >
          Retry this action
        </button>
      )}
      {!active && !run && !record && (
        <p role="status">This execution is unavailable in the current history.</p>
      )}
    </article>
  );
}
