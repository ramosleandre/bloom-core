import { useCallback, useEffect, useRef, useState } from 'react';
import { invoke, isTauri } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { LiveResults, LiveWorkspace } from './LiveWorkspace';
import { ExecutionView } from './ExecutionView';
import { ProcessingStatus } from './ProcessingStatus';
import { useExecutionFlow } from './useExecutionFlow';
import { ActivityView } from './ActivityView';
import { MemoryView } from './MemoryView';
import { ApprovalPanel } from './ApprovalPanel';
import { useBridge } from './bridge';
import type { StartCommand } from './contracts.generated';
import { Dialog } from './Dialog';
import { BloomMark, Icon } from './Icons';
import { PieMenu } from './PieMenu';
import { shortcutLabel, useNativeShortcut } from './native';

type Preferences = {
  accent: 'sage' | 'lilac';
  rotation: number;
  reducedMotion: boolean;
  shortcut: boolean;
};
const defaults: Preferences = {
  accent: 'sage',
  rotation: -90,
  reducedMotion: false,
  shortcut: true,
};
function savedPreferences(): Preferences {
  try {
    const saved = JSON.parse(localStorage.getItem('bloom.preferences') ?? '{}');
    return {
      accent: saved.accent === 'lilac' ? 'lilac' : 'sage',
      rotation: saved.rotation === 0 ? 0 : -90,
      reducedMotion: saved.reducedMotion === true,
      shortcut: saved.shortcut !== false,
    };
  } catch {
    return defaults;
  }
}

export function App() {
  const { state, connection, error, dismissError, send } = useBridge();
  const [page, setPage] = useState<'activity' | 'pie' | 'memory' | 'settings'>('activity');
  const [prefs, setPrefs] = useState(savedPreferences);
  const [submitted, setSubmitted] = useState(false);
  const [nativePie, setNativePie] = useState(isTauri());
  const [nativeError, setNativeError] = useState<string | null>(null);
  const [executionFallback, setExecutionFallback] = useState(false);
  const [previewSelection, setPreviewSelection] = useState('');
  const shownAt = useRef<string | null>(null);
  const submitting = useRef(false);
  const starting = useRef(false);
  const previousPhase = useRef(state.phase);
  const pieWindow = new URLSearchParams(location.search).get('view') === 'pie';
  const runWindow = new URLSearchParams(location.search).get('view') === 'run';
  const executionId = new URLSearchParams(location.search).get('execution');
  const busy = state.phase !== 'idle';
  const connected = connection === 'connected';
  const live = state.mode === 'live';
  const plan = state.plan;
  const latestPlan = plan ?? state.history.find((run) => run.plan)?.plan;
  const phaseId = `${state.phase}:${plan?.request_id ?? ''}:${state.approval?.run_id ?? ''}`;

  useEffect(() => {
    starting.current = false;
    submitting.current = false;
    shownAt.current = null;
    setSubmitted(false);
  }, [phaseId]);
  useEffect(() => {
    if (error) {
      starting.current = false;
      submitting.current = false;
      setSubmitted(false);
    }
  }, [error]);
  useEffect(() => {
    localStorage.setItem('bloom.preferences', JSON.stringify(prefs));
    document.documentElement.dataset.accent = prefs.accent;
    document.documentElement.classList.toggle('reduce-motion', prefs.reducedMotion);
  }, [prefs]);

  useEffect(() => {
    const syncPreferences = (event: StorageEvent) => {
      if (event.key === 'bloom.preferences') setPrefs(savedPreferences());
    };
    window.addEventListener('storage', syncPreferences);
    return () => window.removeEventListener('storage', syncPreferences);
  }, []);

  const openExecution = useCallback(
    async (id: string) => {
      if (isTauri()) {
        return invoke<void>('open_execution', {
          executionId: id,
          activeExecutionId: busy ? state.execution_id : null,
        }).catch((error: unknown) => {
          setNativeError(String(error));
          setExecutionFallback(true);
          invoke('show_main').catch(() => {});
        });
      } else {
        const url = new URL(location.href);
        url.searchParams.set('view', 'run');
        url.searchParams.set('execution', id);
        url.hash = new URLSearchParams({
          token: sessionStorage.getItem('bloom.launch-token') ?? '',
        }).toString();
        window.open(url, `bloom-${id}`, 'width=560,height=680');
      }
    },
    [busy, state.execution_id],
  );
  const start = useCallback(
    (prepared = false, input?: Partial<StartCommand>) => {
      if (!connected) return;
      if (busy) {
        if (live && state.execution_id && !input) openExecution(state.execution_id);
        return;
      }
      if (starting.current) return;
      starting.current = true;
      const launch = () => {
        if (!send({ type: 'start', text: null, file_path: null, action_id: null, ...input }))
          starting.current = false;
      };
      if (isTauri() && !prepared) invoke('prepare_pie').then(launch).catch(launch);
      else launch();
    },
    [connected, busy, send, live, state.execution_id, openExecution],
  );
  const shortcutStatus = useNativeShortcut(
    start,
    prefs.shortcut && connected,
    !pieWindow && !runWindow,
  );
  const onShown = useCallback((at: string) => {
    shownAt.current = at;
  }, []);
  const choose = useCallback(
    (actionId: string | null) => {
      if (!plan || state.phase !== 'choice' || submitting.current) return;
      const sent = send({
        type: 'choice',
        request_id: plan.request_id,
        choice: {
          action_id: actionId,
          shown_at: shownAt.current ?? new Date().toISOString(),
        },
      });
      submitting.current = sent;
      setSubmitted(sent);
    },
    [plan, send, state.phase],
  );
  const respond = useCallback(
    (verdict: 'approve' | 'reject', editedText?: string) => {
      if (!state.approval || submitting.current) return;
      const sent = send({
        type: 'approval',
        response: {
          run_id: state.approval.run_id,
          verdict: editedText === undefined ? verdict : 'edit',
          edited_args: editedText === undefined ? null : { text: editedText },
        },
      });
      submitting.current = sent;
      setSubmitted(sent);
    },
    [state.approval, send],
  );

  useEffect(() => {
    if (!isTauri() || !pieWindow) return;
    let disposed = false;
    let unlisten: (() => void) | undefined;
    listen('bloom-cancel', () => choose(null))
      .then((remove) => {
        if (disposed) remove();
        else unlisten = remove;
      })
      .catch(() => {});
    return () => {
      disposed = true;
      unlisten?.();
    };
  }, [choose, pieWindow]);

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if (runWindow && isTauri() && event.key === 'Escape') {
        event.preventDefault();
        invoke('close_execution').catch((error: unknown) => setNativeError(String(error)));
        return;
      }
      if (
        !runWindow &&
        prefs.shortcut &&
        !shortcutStatus.registered &&
        (event.ctrlKey || event.metaKey) &&
        event.code === 'Space'
      ) {
        event.preventDefault();
        if (!event.repeat) start();
      }
    }
    window.addEventListener('keydown', shortcut);
    return () => window.removeEventListener('keydown', shortcut);
  }, [start, prefs.shortcut, shortcutStatus.registered, runWindow]);

  useEffect(() => {
    if (!isTauri() || pieWindow || runWindow || live) return;
    if (state.phase === 'choice') {
      invoke<boolean>('show_pie')
        .then((anchored) => {
          if (!anchored)
            setNativeError(
              'Your desktop controls overlay placement because global cursor positioning is unavailable.',
            );
        })
        .catch(() => {
          setNativePie(false);
          setNativeError(
            'The floating window could not open. The pie menu is available in this window.',
          );
        });
    } else if (previousPhase.current === 'choice') {
      invoke('hide_pie', { approval: !live && state.phase === 'approval' }).catch(() => {});
    }
    previousPhase.current = state.phase;
  }, [state.phase, pieWindow, runWindow, live]);

  useExecutionFlow(state, connected, isTauri() && !pieWindow && !runWindow && live, {
    open: openExecution,
    fail: (message) => {
      setNativeError(message);
      setNativePie(false);
      setExecutionFallback(true);
      invoke('show_main').catch(() => {});
    },
  });

  useEffect(() => {
    if (isTauri() && pieWindow && !connected)
      invoke('hide_pie', { approval: false }).catch(() => {});
  }, [pieWindow, connected]);

  const menuVisible = state.phase === 'choice' && plan && (!nativePie || pieWindow);
  const approvalVisible =
    !live && state.phase === 'approval' && state.approval && !pieWindow && !runWindow;
  const modalVisible = Boolean(menuVisible || approvalVisible);

  const interaction = (
    <>
      {menuVisible && (
        <Dialog
          title="What would you like to do?"
          eyebrow="YOUR CONTEXT. YOUR CHOICE."
          onCancel={() => choose(null)}
          className="pie-dialog"
          bare={pieWindow}
        >
          {!pieWindow && (
            <p className="dialog-description">
              Suggestions from Bloom’s{' '}
              {plan.decided_by === 'rules-v0' ? 'application-based rules' : plan.decided_by}.
            </p>
          )}
          <PieMenu
            plan={plan}
            onSelect={choose}
            onCancel={() => choose(null)}
            onShown={onShown}
            rotation={prefs.rotation}
            disabled={submitted || !connected}
            dismissOnBackground={pieWindow}
          />
          {!pieWindow && (
            <div className="pie-help">
              <span>
                <kbd>1–{plan.candidates.length}</kbd> select
              </span>
              <span>
                <kbd>↑</kbd>
                <kbd>↓</kbd> navigate
              </span>
              <span>
                <kbd>↵</kbd> confirm
              </span>
              <span>
                <kbd>esc</kbd> cancel
              </span>
            </div>
          )}
          {!pieWindow && (
            <p className="dialog-footnote">
              {live
                ? 'Captured context · Local processing'
                : 'Simulated context · Your selection is sent to the Python core'}
            </p>
          )}
        </Dialog>
      )}
      {approvalVisible && (
        <Dialog
          title="Ready when you are."
          eyebrow="APPROVAL REQUIRED"
          onCancel={() => respond('reject')}
          className="approval-dialog"
        >
          <ApprovalPanel
            request={state.approval!}
            onRespond={respond}
            disabled={submitted || !connected}
            live={live}
          />
        </Dialog>
      )}
    </>
  );

  if (runWindow && executionId)
    return (
      <main className="execution-shell">
        {!connected && (
          <p role="alert">
            Bloom is disconnected. Reconnecting… Restart Bloom if the connection does not return.
          </p>
        )}
        {(error || nativeError) && <p role="alert">{error ?? nativeError}</p>}
        <ExecutionView
          state={state}
          executionId={executionId}
          answer={(request_id, answer) => send({ type: 'answer', request_id, answer })}
          approve={respond}
          cancel={() => send({ type: 'cancel', execution_id: executionId })}
          save={(text) => start(false, { text, action_id: 'notes.save' })}
          reuse={(action_id, text) => start(false, { text, action_id })}
          retry={(input) => start(false, input)}
        />
      </main>
    );

  if (pieWindow)
    return (
      <div className="floating-pie-root">
        {live && connected && ['starting', 'preparing'].includes(state.phase) && (
          <ProcessingStatus state={state} follow />
        )}
        {interaction}
        {!connected && (
          <div className="floating-disconnected" role="alert">
            Bloom is disconnected. Return to the main window.
          </div>
        )}
      </div>
    );

  function update<K extends keyof Preferences>(key: K, value: Preferences[K]) {
    setPrefs((old) => ({ ...old, [key]: value }));
  }

  return (
    <>
      <div
        className="app-layout workspace-shell"
        data-page={page}
        inert={modalVisible || undefined}
      >
        <aside className="sidebar">
          <a
            className="brand"
            href="#"
            onClick={(event) => {
              event.preventDefault();
              setPage('activity');
            }}
            aria-label="Bloom home"
          >
            <BloomMark />
            <span>
              bloom<span className="brand-period">.</span>
            </span>
          </a>
          <div className="workspace-label">Workspace</div>
          <nav aria-label="Main navigation">
            {(
              [
                { id: 'activity', icon: 'activity', label: 'Activity' },
                { id: 'pie', icon: 'pie', label: 'Pie menu' },
                { id: 'memory', icon: 'clock', label: 'Memory' },
                { id: 'settings', icon: 'settings', label: 'Preferences' },
              ] as const
            )
              .filter((item) => item.id !== 'memory' || state.memory)
              .map((item) => (
                <button
                  key={item.id}
                  className={`nav-item ${page === item.id ? 'active' : ''}`}
                  aria-current={page === item.id ? 'page' : undefined}
                  onClick={() => setPage(item.id)}
                >
                  <Icon name={item.icon} size={19} />
                  <span>{item.label}</span>
                  {page === item.id && <span className="nav-dot" />}
                </button>
              ))}
          </nav>
          <div className="sidebar-bottom">
            <div className="local-card">
              <span className={`status-dot ${connected ? 'online' : ''}`} />
              <div>
                <strong>
                  {connected
                    ? 'Core connected'
                    : connection === 'connecting'
                      ? 'Connecting…'
                      : 'Core disconnected'}
                </strong>
                <small>Running on your device</small>
              </div>
            </div>
            <div className="version">
              <span>Bloom Core</span>
              <span>
                v0.0.1 <span className="alpha">DEV</span>
              </span>
            </div>
          </div>
        </aside>
        <div className="main-shell">
          <header className="workspace-header">
            <div>
              <h1>
                {page === 'activity'
                  ? 'Activity'
                  : page === 'pie'
                    ? 'Pie menu'
                    : page === 'memory'
                      ? 'Memory'
                      : 'Preferences'}
              </h1>
              <span className="workspace-mode">{live ? 'Local assistant' : 'Demo mode'}</span>
            </div>
            {page === 'activity' && (
              <button
                className="button primary"
                onClick={() => start()}
                disabled={!connected || busy}
              >
                <Icon name="play" size={16} />
                {busy ? 'Action in progress' : live ? 'Capture context' : 'Start a demo'}
                <span className="button-shortcut">{shortcutLabel}</span>
              </button>
            )}
          </header>
          <main className="main-content">
            {(error || nativeError) && (
              <div className="error-banner" role="alert">
                <Icon name="info" size={18} />
                <span>{error ?? nativeError}</span>
                <button
                  className="icon-button"
                  aria-label="Dismiss notification"
                  onClick={() => {
                    dismissError();
                    setNativeError(null);
                  }}
                >
                  <Icon name="close" size={16} />
                </button>
              </div>
            )}
            {!connected && (
              <div className="connection-notice" role="status">
                <Icon name="terminal" size={18} />
                <span>
                  {connection === 'missing' ? (
                    <>
                      Start <code>make ui</code> and open the launch link printed in your terminal
                      to connect.
                    </>
                  ) : (
                    <>
                      Waiting for the Python core. Your activity will appear when the connection is
                      restored.
                    </>
                  )}
                </span>
              </div>
            )}
            {page === 'activity' && (
              <>
                {busy && (
                  <div className="workspace-current" role="status">
                    <div>
                      <span className="status-dot online" />
                      <strong>
                        {state.phase === 'starting' || state.phase === 'preparing'
                          ? 'Preparing your action…'
                          : state.phase === 'choice'
                            ? 'Waiting for your choice'
                            : state.phase === 'question'
                              ? 'Waiting for your answer'
                              : 'Waiting for your approval'}
                      </strong>
                    </div>
                    {live && state.execution_id && (
                      <button
                        className="button secondary"
                        onClick={() => openExecution(state.execution_id!)}
                      >
                        Open current action
                      </button>
                    )}
                  </div>
                )}
                {live &&
                  (!isTauri() || executionFallback) &&
                  state.execution_id &&
                  ['question', 'preparing', 'approval'].includes(state.phase) && (
                    <ExecutionView
                      state={state}
                      executionId={state.execution_id}
                      answer={(request_id, answer) => send({ type: 'answer', request_id, answer })}
                      approve={respond}
                      cancel={() => send({ type: 'cancel', execution_id: state.execution_id })}
                      save={(text) => start(false, { text, action_id: 'notes.save' })}
                      reuse={(action_id, text) => start(false, { text, action_id })}
                      retry={(input) => start(false, input)}
                    />
                  )}
                {live && <LiveWorkspace state={state} start={(input) => start(false, input)} />}
                <ActivityView
                  history={state.history}
                  executions={state.executions}
                  warning={state.history_warning}
                  live={live}
                  openExecution={
                    live
                      ? (runId) => {
                          const record = state.executions.find((item) => item.run_id === runId);
                          openExecution(record?.execution_id ?? runId);
                        }
                      : undefined
                  }
                />
                {live && (!isTauri() || executionFallback) && (
                  <LiveResults state={state} start={(input) => start(false, input)} />
                )}
                <details className="workspace-help">
                  <summary>Using Bloom</summary>
                  <ol>
                    <li>
                      {live
                        ? 'Select text in your browser and use the shortcut to capture it.'
                        : 'Start a demo to use a fictional email context.'}
                    </li>
                    <li>Choose an action in the pie menu.</li>
                    <li>Answer any questions and review actions that need approval.</li>
                    <li>Reopen past results from Activity.</li>
                  </ol>
                  <p>
                    {live
                      ? 'Context capture depends on application accessibility. You can also provide text or a local document.'
                      : 'Demo mode simulates context capture and action execution.'}
                  </p>
                </details>
              </>
            )}
            {page === 'pie' && (
              <>
                <div className="page-heading">
                  <p className="eyebrow">MAKE ROOM FOR WHAT’S NEXT</p>
                  <h1>Your pie. Your flow.</h1>
                  <p>Actions come from the core. Make the way you reach them feel natural.</p>
                </div>
                <div className="studio-grid">
                  <section className="studio-preview">
                    <div className="card-heading">
                      <div>
                        <h2>Menu preview</h2>
                        <p>
                          {latestPlan
                            ? `Actual suggestions from ${latestPlan.decided_by}`
                            : live
                              ? 'Capture context to receive your first suggestions.'
                              : 'Start a demo to receive your first suggestions.'}
                        </p>
                      </div>
                      <span className="subtle-tag">Preview</span>
                    </div>
                    {latestPlan ? (
                      <PieMenu
                        plan={latestPlan}
                        rotation={prefs.rotation}
                        onSelect={(id) =>
                          setPreviewSelection(
                            latestPlan.candidates.find((candidate) => candidate.action_id === id)
                              ?.label ?? id,
                          )
                        }
                      />
                    ) : (
                      <div className="preview-empty">
                        <BloomMark />
                        <p>Your suggestions will bloom here.</p>
                      </div>
                    )}
                    <p className="preview-caption" role="status">
                      {previewSelection
                        ? `Preview selection: ${previewSelection}. ${live ? 'Capture context' : 'Start a demo'} to submit a real choice.`
                        : 'Preview interactions do not submit an action.'}
                    </p>
                  </section>
                  <section className="settings-card">
                    <p className="eyebrow">LAYOUT</p>
                    <h2>A familiar starting point.</h2>
                    <p>Keep the first suggestion in a position you can remember.</p>
                    <div className="segmented-control" aria-label="First action position">
                      <button
                        aria-pressed={prefs.rotation === -90}
                        onClick={() => update('rotation', -90)}
                      >
                        At the top
                      </button>
                      <button
                        aria-pressed={prefs.rotation === 0}
                        onClick={() => update('rotation', 0)}
                      >
                        On the right
                      </button>
                    </div>
                    <div className="settings-divider" />
                    <h3>Built around your context</h3>
                    <p>
                      The number, labels and order of suggestions are supplied by the Python core.
                      Changing the model will feed this same menu.
                    </p>
                    <button
                      className="button primary full-width"
                      onClick={() => start()}
                      disabled={!connected || busy}
                    >
                      <Icon name="play" size={16} />
                      {live ? 'Capture context' : 'Try a live demo'}
                    </button>
                    <p className="settings-footnote">
                      Use arrows to navigate, Enter to choose, or Escape to close.
                    </p>
                  </section>
                </div>
              </>
            )}
            {page === 'memory' && state.memory && (
              <MemoryView
                memory={state.memory}
                connected={connected}
                change={(change) =>
                  send({
                    type: 'memory',
                    enabled: null,
                    preferences: null,
                    excluded: null,
                    forget: null,
                    ...change,
                  })
                }
              />
            )}
            {page === 'settings' && (
              <>
                <p className="preferences-intro">Preferences are saved on this device.</p>
                <section className="preferences-card">
                  <div className="preference-row">
                    <div>
                      <h3>Accent color</h3>
                      <p>Choose the accent used for controls and selection.</p>
                    </div>
                    <div className="accent-options">
                      <button
                        className="color-option sage"
                        aria-label="Sage accent"
                        aria-pressed={prefs.accent === 'sage'}
                        onClick={() => update('accent', 'sage')}
                      >
                        {prefs.accent === 'sage' && <Icon name="check" size={17} />}
                      </button>
                      <button
                        className="color-option lilac"
                        aria-label="Lilac accent"
                        aria-pressed={prefs.accent === 'lilac'}
                        onClick={() => update('accent', 'lilac')}
                      >
                        {prefs.accent === 'lilac' && <Icon name="check" size={17} />}
                      </button>
                    </div>
                  </div>
                  <div className="preference-row">
                    <div>
                      <h3>Reduce motion</h3>
                      <p>Disable animation and transitions.</p>
                    </div>
                    <input
                      className="toggle"
                      type="checkbox"
                      aria-label="Reduce motion"
                      checked={prefs.reducedMotion}
                      onChange={(event) => update('reducedMotion', event.target.checked)}
                    />
                  </div>
                  <div className="preference-row">
                    <div>
                      <h3>Quick launch</h3>
                      <p>
                        <kbd>{shortcutLabel}</kbd> opens the pie menu.
                        <br />
                        {shortcutStatus.message}
                      </p>
                    </div>
                    <input
                      className="toggle"
                      type="checkbox"
                      aria-label="Enable quick launch"
                      checked={prefs.shortcut}
                      onChange={(event) => update('shortcut', event.target.checked)}
                    />
                  </div>
                  <div className="preference-row">
                    <div>
                      <h3>Connection</h3>
                      <p>Connection to the local Python core.</p>
                    </div>
                    <span className={`connection-label ${connected ? 'connected' : ''}`}>
                      <span className={`status-dot ${connected ? 'online' : ''}`} />
                      {connected ? 'Connected' : 'Disconnected'}
                    </span>
                  </div>
                </section>
                <div className="settings-info">
                  <Icon name="info" size={18} />
                  <p>
                    The pie floats above your workspace. Escape, the centre button or clicking away
                    dismisses it. Questions and results open in a dedicated window.
                  </p>
                </div>
              </>
            )}
          </main>
        </div>
      </div>
      {interaction}
    </>
  );
}
