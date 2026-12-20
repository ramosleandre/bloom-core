import { useState } from 'react';
import type { RunState } from './contracts.generated';
import { FormattedText } from './FormattedText';

export const actions = [
  ['reply.draft', 'Draft a reply'],
  ['calendar.add_event', 'Prepare a calendar event'],
  ['text.summarize', 'Summarize'],
  ['text.translate', 'Translate'],
  ['notes.save', 'Save a note'],
  ['study.explain', 'Explain this passage'],
  ['study.sheet', 'Create a revision sheet'],
  ['study.quiz', 'Quiz me'],
];
export function actionLabel(id?: string | null) {
  return actions.find(([action]) => action === id)?.[1] ?? id ?? 'Your action';
}
type Result = {
  format: string;
  text: string;
  path?: string;
  kind: string;
  model?: string;
  grounding?: string;
};
export function resultOf(detail?: string): Result | null {
  try {
    const value = JSON.parse(detail ?? '');
    return value.format === 'bloom-result-v1' && typeof value.text === 'string' ? value : null;
  } catch {
    return null;
  }
}
export function ResultPanel({
  run,
  busy,
  save,
  heading = true,
}: {
  run: RunState;
  busy: boolean;
  save: (text: string) => void;
  heading?: boolean;
}) {
  const result = resultOf(run.result?.detail);
  const [edited, setEdited] = useState<string | null>(null);
  const [copyStatus, setCopyStatus] = useState('');
  const [choices, setChoices] = useState<Record<number, number>>({});
  if (run.status === 'failed') return <p role="alert">{run.error ?? 'The action failed.'}</p>;
  if (run.status === 'cancelled')
    return <p role="status">Action cancelled. No result was saved.</p>;
  if (!result || run.status !== 'done') return null;
  let quiz: {
    warning?: string | null;
    questions: Array<{
      question: string;
      options: string[];
      answer: number;
      explanation: string;
      evidence?: string;
    }>;
  } | null = null;
  if (result.kind === 'quiz') {
    try {
      const candidate = JSON.parse(result.text);
      if (
        Array.isArray(candidate?.questions) &&
        candidate.questions.length > 0 &&
        candidate.questions.every(
          (item: { question: unknown; options: unknown; answer: unknown }) =>
            typeof item.question === 'string' &&
            Array.isArray(item.options) &&
            item.options.length === 4 &&
            item.options.every(
              (option) =>
                typeof option === 'string' &&
                option.trim().length >= 2 &&
                !/^[a-d][.)]?$/i.test(option.trim()),
            ) &&
            new Set(item.options).size === 4 &&
            Number.isInteger(item.answer) &&
            Number(item.answer) >= 0 &&
            Number(item.answer) < 4,
        )
      ) {
        quiz = candidate;
      }
    } catch {
      /* Older result stays readable. */
    }
  }
  return (
    <div className="result-panel">
      {heading && <h2>Your result</h2>}
      {result.grounding && (
        <p className="result-meta">
          {result.grounding === 'source-excerpts'
            ? 'Selected source excerpts'
            : result.grounding === 'guided-source'
              ? 'Guided source reading'
              : 'Generated locally'}
        </p>
      )}
      {quiz?.warning && <p role="status">{quiz.warning}</p>}
      {result.kind === 'quiz' && !quiz && (
        <p role="alert">
          This saved quiz has incomplete answers. Generate a new quiz from its source context.
        </p>
      )}
      {quiz ? (
        quiz.questions.map((item, index) => {
          const chosen = choices[index];
          return (
            <fieldset key={index}>
              <legend>
                {index + 1}. {item.question}
              </legend>
              {item.options.map((option, i) => (
                <label
                  className={`quiz-option${chosen === i ? ' selected' : ''}${chosen !== undefined && i === item.answer ? ' correct' : ''}`}
                  key={i}
                >
                  <input
                    type="radio"
                    name={`${run.run_id}:${index}`}
                    checked={chosen === i}
                    disabled={chosen !== undefined}
                    onChange={() => setChoices((old) => ({ ...old, [index]: i }))}
                  />
                  <span>
                    <b>{String.fromCharCode(65 + i)}.</b> {option}
                  </span>
                </label>
              ))}
              {chosen !== undefined && (
                <div className="quiz-correction" role="status">
                  <p>
                    {chosen === item.answer
                      ? 'Correct.'
                      : `Correct answer: ${item.options[item.answer]}`}{' '}
                    {item.explanation}
                  </p>
                  {item.evidence && <blockquote>{item.evidence}</blockquote>}
                </div>
              )}
            </fieldset>
          );
        })
      ) : result.kind !== 'quiz' ? (
        <>
          <FormattedText text={edited ?? result.text} />
          <details>
            <summary>Edit result</summary>
            <textarea
              aria-label="Edit result"
              value={edited ?? result.text}
              onChange={(e) => setEdited(e.target.value)}
              maxLength={48000}
            />
          </details>
        </>
      ) : null}
      {result.path && (
        <p>
          Saved to <code>{result.path}</code>
        </p>
      )}
      {result.model && (
        <details className="result-info">
          <summary>Result details</summary>
          <p>
            Generated locally with <code>{result.model}</code>.
          </p>
        </details>
      )}
      <div className="live-actions">
        <button
          className="button secondary"
          onClick={() => {
            navigator.clipboard
              .writeText(edited ?? result.text)
              .then(() => setCopyStatus('Copied'))
              .catch(() => setCopyStatus('Copy unavailable. Select the text to copy it.'));
          }}
        >
          Copy result
        </button>
        <button
          className="button secondary"
          disabled={busy}
          onClick={() => save(edited ?? result.text)}
        >
          Save result as a note
        </button>
      </div>
      <span role="status">{copyStatus}</span>
    </div>
  );
}
