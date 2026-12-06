import { useEffect } from 'react';
import { ChevronRight, ExternalLink, PanelRightClose, Search } from 'lucide-react';
import type { Turn } from '../api';
import { displayUrl, groupSources } from './sources';

type Props = {
  turn: Turn | undefined;
  highlight: number | null;
  onClose: () => void;
};

function searchNote(turn: Turn) {
  const { searches, question } = turn;
  if (searches.length > 1) return `Split into ${searches.length} searches, one per topic`;
  if (searches.length === 1 && searches[0].trim().toLowerCase() !== question.trim().toLowerCase()) {
    return 'Rewritten from your message';
  }
  return null;
}

/** What happened behind an answer: the searches that ran and the documents the model read. */
export function ContextPanel({ turn, highlight, onClose }: Props) {
  const documents = groupSources(turn?.sources ?? []);
  const characters = turn?.sources.reduce((total, passage) => total + passage.content.length, 0) ?? 0;

  useEffect(() => {
    if (highlight) {
      document.getElementById(`source-${highlight}`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  }, [highlight, turn?.id]);

  return (
    <aside id="context-panel" className="context" aria-labelledby="context-title">
      <div className="context-header">
        <h2 id="context-title">Context</h2>
        <button type="button" className="icon-button" onClick={onClose} aria-label="Close context">
          <PanelRightClose size={18} strokeWidth={1.75} aria-hidden="true" />
        </button>
      </div>

      <div className="context-body">
        {!turn ? (
          <p className="context-empty">
            Ask a question. The searches and sources behind each answer appear here.
          </p>
        ) : (
          <>
            <section className="context-section">
              <h3>Your message</h3>
              <p className="context-question">{turn.question}</p>
            </section>

            <section className="context-section">
              <h3>Searched</h3>
              {turn.searches.length > 0 ? (
                <>
                  <ol className="search-list">
                    {turn.searches.map((query) => (
                      <li key={query}>
                        <Search size={14} strokeWidth={1.75} aria-hidden="true" />
                        <span>{query}</span>
                      </li>
                    ))}
                  </ol>
                  {searchNote(turn) && <span className="tag">{searchNote(turn)}</span>}
                </>
              ) : (
                <p className="context-empty">
                  {turn.id === 'pending'
                    ? 'Understanding your question…'
                    : turn.sources.length ? 'Not recorded for this older answer.' : 'No search: a conversation reply.'}
                </p>
              )}
            </section>

            {documents.length > 0 && (
              <section className="context-section">
                <h3>Sources · {documents.length}</h3>
                <ol className="doc-list">
                  {documents.map((document, index) => {
                    const number = index + 1;
                    return (
                      <li
                        key={document.key}
                        id={`source-${number}`}
                        className={number === highlight ? 'doc is-highlighted' : 'doc'}
                      >
                        <div className="doc-head">
                          <span className="doc-number">{number}</span>
                          <div>
                            {document.url ? (
                              <a className="doc-title" href={document.url} target="_blank" rel="noopener noreferrer">
                                {document.title}
                                <ExternalLink size={12} strokeWidth={2} aria-label="(opens in a new tab)" />
                              </a>
                            ) : (
                              <span className="doc-title">{document.title}</span>
                            )}
                            <span className="doc-url">{document.url ? displayUrl(document.url) : document.filename}</span>
                          </div>
                        </div>
                        <details>
                          <summary>
                            <ChevronRight size={14} strokeWidth={2} aria-hidden="true" />
                            {document.passages.length} {document.passages.length === 1 ? 'passage' : 'passages'}
                          </summary>
                          {document.passages.map((passage) => (
                            <p className="passage" key={passage.id}>{passage.content}</p>
                          ))}
                        </details>
                      </li>
                    );
                  })}
                </ol>
                <p className="context-footer">
                  {turn.sources.length} passages · {characters.toLocaleString()} characters read by the model
                </p>
              </section>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
