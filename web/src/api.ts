export type Passage = {
  id: number;
  source: string | null;
  url?: string | null;
  content: string;
};

export type Turn = {
  id: string;
  question: string;
  answer: string;
  sources: Passage[];
  searches: string[]; // searches the answer ran (rewritten follow-ups); empty for small talk
};

export type ChatSummary = { id: string; title: string };
export type Chat = ChatSummary & { turns: Turn[] };
// A sent message also returns the chat title, which the first real question replaces.
export type SentTurn = Turn & { title: string };

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function request<T>(path: string, body?: object, signal?: AbortSignal, method = 'POST'): Promise<T> {
  const response = await fetch(`/api/conversations${path}`, {
    signal,
    ...(body && {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    const detail = typeof error?.detail === 'string' ? error.detail : 'Could not complete the request.';
    throw new ApiError(detail, response.status);
  }
  return response.json();
}

export function listChats(signal: AbortSignal) {
  return request<ChatSummary[]>('', undefined, signal);
}

export function createChat(id: string) {
  return request<ChatSummary>('', { id });
}

export function loadChat(id: string, signal?: AbortSignal) {
  return request<Chat>(`/${id}`, undefined, signal);
}


export function renameChat(id: string, title: string) {
  return request<ChatSummary>(`/${id}`, { title }, undefined, 'PATCH');
}

export async function deleteChat(id: string) {
  const response = await fetch(`/api/conversations/${id}`, { method: 'DELETE' });
  if (!response.ok && response.status !== 404) {
    throw new ApiError("Couldn't delete this conversation.", response.status);
  }
}

export type Stage = 'understanding' | 'writing';

/** Events of a streamed answer, one JSON object per line (see api/main.py). */
export type StreamEvent =
  | { type: 'status'; stage: Stage }
  | { type: 'plan'; searches: string[]; sources: Passage[] }
  | { type: 'token'; text: string };

type ServerEvent =
  | StreamEvent
  | { type: 'done'; turn: SentTurn }
  | { type: 'error'; status: number; detail: string };

/**
 * Sends a question and reads the answer as it is written. `onEvent` receives the
 * progress (status, sources, text); the promise resolves with the saved turn.
 * Aborting `signal` (stop button) cancels the request: the server stops and saves nothing.
 */
export async function streamMessage(
  id: string,
  body: { question: string; request_id: string; regenerate: boolean },
  onEvent: (event: StreamEvent) => void,
  signal: AbortSignal,
): Promise<SentTurn> {
  const response = await fetch(`/api/conversations/${id}/messages/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok || !response.body) {
    const error = await response.json().catch(() => null);
    const detail = typeof error?.detail === 'string' ? error.detail : 'Could not complete the request.';
    throw new ApiError(detail, response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let newline: number;
    while ((newline = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, newline).trim();
      buffer = buffer.slice(newline + 1);
      if (!line) continue;
      const event = JSON.parse(line) as ServerEvent;
      if (event.type === 'error') throw new ApiError(event.detail, event.status);
      if (event.type === 'done') return event.turn;
      onEvent(event);
    }
  }
  throw new ApiError('The response stopped early. Try again.', 503);
}
