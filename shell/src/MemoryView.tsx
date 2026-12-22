import { useState } from 'react';
import type { MemoryCommand, MemoryView as Memory } from './contracts.generated';
import { actionLabel } from './ResultPanel';

const places: Record<string, string> = {
  'user.input': 'Text you entered',
  'local.document': 'Document',
};
type Change = Partial<Omit<MemoryCommand, 'type'>>;

export function MemoryView({
  memory,
  connected,
  change,
}: {
  memory: Memory;
  connected: boolean;
  change: (change: Change) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  if (memory.warning)
    return (
      <p className="context-warning" role="alert">
        {memory.warning}
      </p>
    );
  return (
    <>
      <p className="preferences-intro">
        Kept for 30 days, on this device only: the action you chose, the app, the site, the window
        title and a short excerpt of the replies Bloom drafted. The text on your screen is not kept
        here. Activity has its own history.
      </p>
      <section className="preferences-card">
        <div className="preference-row">
          <div>
            <h3>Remember my choices</h3>
            <p>Your usual action comes first in the pie menu. Turning this off erases nothing.</p>
          </div>
          <input
            className="toggle"
            type="checkbox"
            aria-label="Remember my choices"
            checked={memory.enabled}
            disabled={!connected}
            onChange={(event) => change({ enabled: event.target.checked })}
          />
        </div>
        <Field
          title="My preferences"
          help="How Bloom should write for you: tone, language, signature."
          placeholder="Friendly but short. Sign as Sam."
          saved={memory.preferences}
          maxLength={600}
          disabled={!connected}
          save={(text) => change({ preferences: text })}
        />
        <Field
          title="Private places"
          help="Bloom never reads these apps and sites. One per line. Password managers are always private."
          placeholder={'mybank.example\nsignal'}
          saved={memory.excluded.join('\n')}
          maxLength={3000}
          disabled={!connected}
          save={(text) =>
            change({
              excluded: text
                .split('\n')
                .slice(0, 100)
                .map((line) => line.trim().slice(0, 300)),
            })
          }
        />
      </section>
      <section className="memory-entries" aria-labelledby="memory-entries-title">
        <header>
          <h2 id="memory-entries-title">What Bloom remembers</h2>
          {memory.entries.length > 0 && (
            <button
              className="button secondary"
              disabled={!connected}
              onBlur={() => setConfirming(false)}
              onClick={() => {
                if (confirming) change({ forget: 'all' });
                setConfirming(!confirming);
              }}
            >
              {confirming ? 'Confirm: forget everything' : 'Forget everything'}
            </button>
          )}
        </header>
        {memory.entries.length === 0 && <p>Nothing yet.</p>}
        <ul>
          {memory.entries.map((entry) => (
            <li key={entry.id}>
              <div>
                <strong>{actionLabel(entry.action_id)}</strong>
                <span>
                  {[
                    places[entry.app] ?? (entry.site || entry.app),
                    entry.kind,
                    new Date(entry.at).toLocaleString(),
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </span>
                {entry.title && <p>{entry.title}</p>}
                {entry.excerpt && <blockquote>{entry.excerpt}</blockquote>}
              </div>
              <button
                className="button secondary"
                aria-label={`Forget: ${actionLabel(entry.action_id)}, ${entry.title || entry.app}`}
                disabled={!connected}
                onClick={() => change({ forget: entry.id })}
              >
                Forget
              </button>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}

function Field({
  title,
  help,
  placeholder,
  saved,
  maxLength,
  disabled,
  save,
}: {
  title: string;
  help: string;
  placeholder: string;
  saved: string;
  maxLength: number;
  disabled: boolean;
  save: (text: string) => void;
}) {
  // null shows what the core kept, which can differ from what was typed (an address becomes a site).
  const [draft, setDraft] = useState<string | null>(null);
  const text = draft ?? saved;
  return (
    <form
      className="memory-field"
      onSubmit={(event) => {
        event.preventDefault();
        save(text);
        setDraft(null);
      }}
    >
      <label>
        <h3>{title}</h3>
        <p>{help}</p>
        <textarea
          aria-label={title}
          rows={3}
          value={text}
          placeholder={placeholder}
          maxLength={maxLength}
          disabled={disabled}
          onChange={(event) => setDraft(event.target.value)}
        />
      </label>
      <button className="button secondary" disabled={disabled || text === saved}>
        Save
      </button>
    </form>
  );
}
