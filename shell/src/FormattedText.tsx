import { Fragment, type ReactNode } from 'react';

// A deliberately small, inert Markdown subset. React escapes all source/model text;
// raw HTML, images and links never become executable or remote content.
function inline(text: string): ReactNode[] {
  return text
    .split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
    .map((part, index) =>
      part.startsWith('**') ? (
        <strong key={index}>{part.slice(2, -2)}</strong>
      ) : part.startsWith('`') ? (
        <code key={index}>{part.slice(1, -1)}</code>
      ) : (
        <Fragment key={index}>{part}</Fragment>
      ),
    );
}
export function FormattedText({ text }: { text: string }) {
  const clean = text
    .trim()
    .replace(/^```(?:markdown|md)?\s*\n/i, '')
    .replace(/\n```$/, '');
  const blocks = clean.split(/\n\s*\n/);
  return (
    <div className="formatted-text">
      {blocks.map((block, index) => {
        const lines = block.split('\n');
        if (/^#{1,3}\s/.test(lines[0])) {
          return (
            <section key={index}>
              <h3>{inline(lines[0].replace(/^#{1,3}\s+/, ''))}</h3>
              {lines.length > 1 && <FormattedText text={lines.slice(1).join('\n')} />}
            </section>
          );
        }
        if (lines.every((line) => /^\s*[-*]\s/.test(line)))
          return (
            <ul key={index}>
              {lines.map((line, i) => (
                <li key={i}>{inline(line.replace(/^\s*[-*]\s+/, ''))}</li>
              ))}
            </ul>
          );
        if (lines.every((line) => /^\s*\d+[.)]\s/.test(line)))
          return (
            <ol key={index}>
              {lines.map((line, i) => (
                <li key={i}>{inline(line.replace(/^\s*\d+[.)]\s+/, ''))}</li>
              ))}
            </ol>
          );
        return <p key={index}>{inline(block)}</p>;
      })}
    </div>
  );
}
