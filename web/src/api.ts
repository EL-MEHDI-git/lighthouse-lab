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

async function request<T>(path: string, body?: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/api/conversations${path}`, {
    signal,
    ...(body && {
      method: 'POST',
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

export function sendMessage(id: string, question: string, requestId: string) {
  return request<SentTurn>(`/${id}/messages`, { question, request_id: requestId });
}
