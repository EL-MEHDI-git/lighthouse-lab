import type { Passage } from '../api';

export type SourceDocument = {
  key: string;
  title: string;
  filename: string | null;
  url: string | null;
  passages: Passage[];
};

/**
 * Passages grouped by document, in order of first appearance. This is the order
 * the API numbers documents in the context, so document n is citation [n].
 */
export function groupSources(passages: Passage[]): SourceDocument[] {
  const documents = new Map<string, SourceDocument>();
  for (const passage of passages) {
    const key = passage.source ? `document:${passage.source}` : `passage:${passage.id}`;
    const existing = documents.get(key);
    if (existing) {
      existing.passages.push(passage);
      continue;
    }
    const title = passage.source
      ?.replace(/^(news|research|engineering|announcements)_/i, '')
      .replace(/\.md$/i, '')
      .replace(/[-_]+/g, ' ')
      .trim();
    documents.set(key, {
      key,
      title: title ? title[0].toUpperCase() + title.slice(1) : 'Untitled document',
      filename: passage.source,
      url: passage.url ?? null,
      passages: [passage],
    });
  }
  return Array.from(documents.values());
}

export function displayUrl(url: string) {
  try {
    const { hostname, pathname } = new URL(url);
    return hostname.replace(/^www\./, '') + pathname.replace(/\/$/, '');
  } catch {
    return url;
  }
}
