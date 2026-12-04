import type { Passage } from './api';

export function groupSources(passages: Passage[]) {
  const documents = new Map<string, {
    title: string;
    filename: string | null;
    url: string | null;
    passages: Passage[];
  }>();
  for (const passage of passages) {
    const key = passage.source ? `document:${passage.source}` : `passage:${passage.id}`;
    const document = documents.get(key);
    if (document) {
      document.passages.push(passage);
      continue;
    }

    const title = passage.source
      ?.replace(/^(news|research|engineering|announcements)_/i, '')
      .replace(/\.md$/i, '')
      .replace(/[-_]+/g, ' ')
      .trim();

    documents.set(key, {
      title: title ? title[0].toUpperCase() + title.slice(1) : 'Untitled document',
      filename: passage.source,
      url: passage.url ?? null,
      passages: [passage],
    });
  }

  return Array.from(documents, ([key, document]) => ({ key, ...document }));
}

type Documents = ReturnType<typeof groupSources>;

function displayUrl(url: string) {
  try {
    const { hostname, pathname } = new URL(url);
    return hostname.replace(/^www\./, '') + pathname.replace(/\/$/, '');
  } catch {
    return url;
  }
}

function DocumentTitle({ title, url }: { title: string; url: string | null }) {
  if (!url) return <>{title}</>;
  return (
    <a href={url} target="_blank" rel="noopener noreferrer">
      {title}<span className="external" aria-label="(opens in a new tab)">↗</span>
    </a>
  );
}

/** Articles cited under an answer: one numbered link per document. */
export function SourceLinks({ documents }: { documents: Documents }) {
  return (
    <ol className="source-links" aria-label="Sources">
      {documents.map(({ key, title, url }) => (
        <li key={key}>
          <DocumentTitle title={title} url={url} />
          {url && <small>{displayUrl(url)}</small>}
        </li>
      ))}
    </ol>
  );
}

/** Retrieved passages, grouped by document, readable in place. */
export function Sources({ documents }: { documents: Documents }) {
  return (
    <div className="source-list">
      {documents.map(({ key, title, passages }) => (
        <details className="source" key={key}>
          <summary>
            {title}<small>{passages.length} {passages.length === 1 ? 'passage' : 'passages'}</small>
          </summary>
          <div className="passages">
            {passages.map((passage) => <p key={passage.id}>{passage.content}</p>)}
          </div>
        </details>
      ))}
    </div>
  );
}

export function SourceDocuments({ documents }: { documents: Documents }) {
  return (
    <ul className="source-list original-documents">
      {documents.map(({ key, title, filename, url }) => (
        <li className="source" key={key}>
          <span className="document-icon" aria-hidden="true">≡</span>
          <div>
            <strong><DocumentTitle title={title} url={url} /></strong>
            <small>{url ? displayUrl(url) : filename}</small>
          </div>
        </li>
      ))}
    </ul>
  );
}
