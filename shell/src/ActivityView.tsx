import { Fragment, useState } from 'react';
import type { ExecutionRecord, RunState } from './contracts.generated';
import { actionLabel } from './ResultPanel';
import { riskLabel } from './ApprovalPanel';
import { actionIcon, Icon } from './Icons';

export function runLabel(run: RunState, selectedAction?: string | null) {
  const id = run.chosen?.action_id ?? selectedAction;
  if (id) return run.plan?.candidates.find((c) => c.action_id === id)?.label ?? actionLabel(id);
  return run.status === 'cancelled' ? 'Menu dismissed' : 'Run';
}
function outcome(run: RunState) {
  if (run.status === 'done') return run.result?.ok === false ? 'failed' : 'completed';
  return run.status === 'cancelled' ? 'cancelled' : 'failed';
}
function dayLabel(at: string) {
  const date = new Date(at);
  const today = new Date();
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  if (date.toDateString() === today.toDateString()) return 'Today';
  if (date.toDateString() === yesterday.toDateString()) return 'Yesterday';
  return date.toLocaleDateString([], { day: 'numeric', month: 'short', year: 'numeric' });
}
export function ActivityView({
  history,
  warning,
  openExecution,
  executions = [],
  live = false,
}: {
  history: RunState[];
  warning?: string | null;
  openExecution?: (runId: string) => void;
  executions?: ExecutionRecord[];
  live?: boolean;
}) {
  const [filter, setFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<string | null>(null);
  const records = new Map(executions.map((record) => [record.run_id, record]));
  const label = (run: RunState) => runLabel(run, records.get(run.run_id)?.action_id);
  const source = (run: RunState) => {
    const record = records.get(run.run_id);
    return (
      record?.observation?.window_title ||
      record?.observation?.url ||
      record?.context_source ||
      (live ? 'Source not retained' : 'Demo session')
    );
  };
  const runs = history.filter(
    (run) =>
      (filter === 'all' || outcome(run) === filter) &&
      `${label(run)} ${source(run)} ${run.run_id} ${run.plan?.decided_by ?? ''}`
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  return (
    <section className="activity-card" aria-labelledby="activity-heading">
      <div className="card-heading">
        <h2 id="activity-heading">
          Recent activity <span className="count">{history.length}</span>
        </h2>
      </div>
      <div className="activity-tools">
        <div className="filter-tabs" aria-label="Filter activity">
          {['all', 'completed', 'cancelled', 'failed'].map((value) => (
            <button
              key={value}
              aria-pressed={filter === value}
              className={filter === value ? 'selected' : ''}
              onClick={() => setFilter(value)}
            >
              {value[0].toUpperCase() + value.slice(1)}
            </button>
          ))}
        </div>
        <label className="search-field">
          <Icon name="search" size={16} />
          <input
            aria-label="Search activity"
            value={search}
            placeholder="Search activity"
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
      </div>
      {warning && (
        <p className="history-warning" role="status">
          {warning}
        </p>
      )}
      {runs.length === 0 ? (
        <div className="empty-state">
          <h3>{history.length ? 'No matching activity' : 'No activity yet'}</h3>
          <p>
            {history.length
              ? 'Try a different filter or search.'
              : live
                ? 'Capture context with the shortcut to start an action. Results will appear here.'
                : 'Start a demo and choose an action to see its outcome here.'}
          </p>
        </div>
      ) : (
        <div className="activity-list">
          {runs.map((run, index) => {
            const result = outcome(run);
            const expanded = selected === run.run_id;
            const date = dayLabel(run.trigger.at);
            return (
              <Fragment key={run.run_id}>
                {(index === 0 || date !== dayLabel(runs[index - 1].trigger.at)) && (
                  <h3 className="activity-date">{date}</h3>
                )}
                <div className="activity-entry">
                  <div className="activity-item">
                    <button
                      className={`activity-row ${expanded ? 'expanded' : ''}`}
                      aria-expanded={openExecution ? undefined : expanded}
                      onClick={() =>
                        openExecution
                          ? openExecution(run.run_id)
                          : setSelected(expanded ? null : run.run_id)
                      }
                    >
                      <span className="row-action">
                        <span className={`action-icon ${result}`}>
                          <Icon
                            name={run.chosen ? actionIcon(run.chosen.action_id) : 'pie'}
                            size={19}
                          />
                        </span>
                        <span className="row-copy">
                          <strong>{label(run)}</strong>
                          <small title={source(run)}>{source(run)}</small>
                        </span>
                      </span>
                      <span className={`outcome ${result}`}>
                        <span />
                        {result[0].toUpperCase() + result.slice(1)}
                      </span>
                      <time
                        dateTime={run.trigger.at}
                        title={new Date(run.trigger.at).toLocaleString()}
                      >
                        {new Date(run.trigger.at).toLocaleTimeString([], {
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                        <Icon name="arrow" size={15} />
                      </time>
                    </button>
                    {openExecution && (
                      <button
                        className="icon-button activity-detail-toggle"
                        aria-label={`Execution details: ${label(run)}`}
                        aria-expanded={expanded}
                        onClick={() => setSelected(expanded ? null : run.run_id)}
                      >
                        <Icon name="info" size={17} />
                      </button>
                    )}
                  </div>
                  {expanded && (
                    <div className="run-details">
                      {openExecution && (
                        <button
                          className="button secondary"
                          onClick={() => openExecution(run.run_id)}
                        >
                          Open execution window
                        </button>
                      )}
                      <div className="detail-summary">
                        <span>
                          <span className="eyebrow">Risk level</span>
                          <strong>{riskLabel(run.effective)}</strong>
                        </span>
                        <span>
                          <span className="eyebrow">Human response</span>
                          <strong>{run.approval?.verdict ?? 'Not requested'}</strong>
                        </span>
                        <span>
                          <span className="eyebrow">Date</span>
                          <strong>{new Date(run.trigger.at).toLocaleDateString()}</strong>
                        </span>
                      </div>
                      {run.chosen && !openExecution && (
                        <p className="run-preview">{run.chosen.preview}</p>
                      )}
                      {run.gate_reasons.map((reason) => (
                        <p className="detail-reason" key={reason}>
                          <Icon name="shield" size={15} />
                          {reason}
                        </p>
                      ))}
                      {run.result && !openExecution && (
                        <p className="result-detail">{run.result.detail}</p>
                      )}
                      {run.error && <p className="run-error">{run.error}</p>}
                      <div className="timing-chips">
                        {Object.entries(run.timings_ms ?? {}).map(([step, ms]) => (
                          <span key={step}>
                            {step.replaceAll('_', ' ')} <b>{ms} ms</b>
                          </span>
                        ))}
                      </div>
                      <details className="technical-details">
                        <summary>Technical details</summary>
                        <pre>{JSON.stringify(run, null, 2)}</pre>
                      </details>
                    </div>
                  )}
                </div>
              </Fragment>
            );
          })}
        </div>
      )}
      <footer className="activity-footer">
        <span>Saved on this device</span>
        <span className="muted">Latest 100 runs</span>
      </footer>
    </section>
  );
}
