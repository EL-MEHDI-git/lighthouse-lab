import { useLayoutEffect, useRef, useState } from 'react';
import type { KeyboardEvent, ReactNode } from 'react';
import Markdown from 'react-markdown';
import { ArrowUp, Check, Copy, FileText, Lighthouse } from 'lucide-react';
import type { Turn } from '../api';
import { groupSources } from './sources';

const CITATION = /\[(\d+(?:\s*,\s*\d+)*)\]/g;

// "[1, 2]" in the answer → two markdown links the renderer turns into citation chips.
function linkCitations(text: string) {
  return text.replace(CITATION, (_, group: string) =>
    group.split(',').map((n) => `[${n.trim()}](#cite-${n.trim()})`).join(''),
  );
}

function Answer({ text, titles, onCite }: { text: string; titles: string[]; onCite: (n: number) => void }) {
  return (
    <div className="answer">
      <Markdown
        components={{
          a: ({ href, children }) => {
            const match = href?.match(/^#cite-(\d+)$/);
            if (!match) return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>;
            const number = Number(match[1]);
            if (number < 1 || number > titles.length) return <>[{children}]</>;
            return (
              <button
                type="button"
                className="cite"
                title={titles[number - 1]}
                aria-label={`Source ${number}: ${titles[number - 1]}`}
                onClick={() => onCite(number)}
              >
                {number}
              </button>
            );
          },
        }}
      >
        {linkCitations(text)}
      </Markdown>
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="reply-action"
      onClick={() => {
        navigator.clipboard.writeText(text).then(() => {
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1500);
        }).catch(() => undefined);
      }}
    >
      {copied ? <Check size={15} strokeWidth={1.75} aria-hidden="true" /> : <Copy size={15} strokeWidth={1.75} aria-hidden="true" />}
      {copied ? 'Copied' : 'Copy'}
    </button>
  );
}

function Reply({ children }: { children: ReactNode }) {
  return (
    <div className="reply">
      <span className="reply-avatar" aria-hidden="true">
        <Lighthouse size={16} strokeWidth={1.75} />
      </span>
      <div className="reply-body">{children}</div>
    </div>
  );
}

type TurnProps = {
  turn: Turn;
  showingContext: boolean;
  onShowContext: (highlight: number | null) => void;
};

export function TurnView({ turn, showingContext, onShowContext }: TurnProps) {
  const titles = groupSources(turn.sources).map((document) => document.title);
  return (
    <article className="turn">
      <p className="user-message">{turn.question}</p>
      <Reply>
        <Answer text={turn.answer} titles={titles} onCite={(number) => onShowContext(number)} />
        <div className="reply-actions">
          {titles.length > 0 && (
            <button
              type="button"
              className="reply-action"
              aria-pressed={showingContext}
              aria-controls="context-panel"
              onClick={() => onShowContext(null)}
            >
              <FileText size={15} strokeWidth={1.75} aria-hidden="true" />
              {titles.length} {titles.length === 1 ? 'source' : 'sources'}
            </button>
          )}
          <CopyButton text={turn.answer} />
        </div>
      </Reply>
    </article>
  );
}

export function PendingTurn({ question }: { question: string }) {
  return (
    <div className="turn">
      <p className="user-message">{question}</p>
      <Reply>
        <p className="thinking" role="status">
          <span className="dots" aria-hidden="true"><span /><span /><span /></span>
          Understanding, searching and writing…
        </p>
      </Reply>
    </div>
  );
}

const EXAMPLES = [
  'What is contextual retrieval?',
  'Compare Claude 3.5 Sonnet and Claude 3 Opus',
  "Qu'est-ce que le Model Context Protocol ?",
  'How does Anthropic approach red teaming?',
];

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 18) return 'Good afternoon';
  return 'Good evening';
}

export function Welcome({ onAsk }: { onAsk: (question: string) => void }) {
  return (
    <div className="welcome">
      <span className="welcome-mark" aria-hidden="true">
        <Lighthouse size={26} strokeWidth={1.5} />
      </span>
      <h2>{greeting()}</h2>
      <p>Ask about Anthropic's research, safety work, Claude models and engineering. Every answer cites its sources.</p>
      <div className="examples">
        {EXAMPLES.map((example) => (
          <button key={example} type="button" className="example" onClick={() => onAsk(example)}>
            {example}
          </button>
        ))}
      </div>
    </div>
  );
}

type ComposerProps = {
  value: string;
  busy: boolean;
  inputRef: React.RefObject<HTMLTextAreaElement | null>;
  onChange: (value: string) => void;
  onSend: () => void;
};

export function Composer({ value, busy, inputRef, onChange, onSend }: ComposerProps) {
  const local = useRef<HTMLTextAreaElement | null>(null);

  // Grow with the text, up to the CSS max-height. Also refit when the box's width
  // changes (window resized, context panel opened): wrapped text takes fewer lines.
  useLayoutEffect(() => {
    const element = local.current;
    if (!element) return;
    const fit = () => {
      element.style.height = 'auto';
      element.style.height = `${element.scrollHeight}px`;
    };
    fit();
    let width = element.clientWidth;
    const observer = new ResizeObserver(() => {
      if (element.clientWidth !== width) {
        width = element.clientWidth;
        fit();
      }
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [value]);

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      onSend();
    }
  }

  return (
    <form
      className="composer"
      onSubmit={(event) => { event.preventDefault(); onSend(); }}
    >
      <textarea
        ref={(element) => { local.current = element; inputRef.current = element; }}
        rows={1}
        aria-label="Ask a question"
        placeholder="Ask about Anthropic research…"
        value={value}
        maxLength={4000}
        readOnly={busy}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={onKeyDown}
      />
      <button type="submit" className="send" disabled={busy || !value.trim()} aria-label="Send">
        <ArrowUp size={18} strokeWidth={2} aria-hidden="true" />
      </button>
    </form>
  );
}
