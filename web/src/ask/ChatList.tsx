import { useState } from 'react';
import { Search, SquarePen } from 'lucide-react';
import type { ChatSummary } from '../api';

type Props = {
  chats: ChatSummary[];
  status: 'loading' | 'ready' | 'error';
  activeId: string;
  busy: boolean;
  open: boolean;
  onOpen: (id: string) => void;
  onNewChat: () => void;
  onRetry: () => void;
};

/** The Ask module's list panel: new chat, search, and saved conversations. */
export function ChatList({ chats, status, activeId, busy, open, onOpen, onNewChat, onRetry }: Props) {
  const [query, setQuery] = useState('');
  const filter = query.trim().toLowerCase();
  const shown = filter ? chats.filter((chat) => chat.title.toLowerCase().includes(filter)) : chats;

  return (
    <aside id="chat-list" className={open ? 'chat-list is-open' : 'chat-list'} aria-label="Conversations">
      <div className="chat-list-header">
        <h1>Ask</h1>
        <button
          type="button"
          className="icon-button"
          onClick={onNewChat}
          disabled={busy}
          aria-label="New chat"
          data-tooltip="New chat"
        >
          <SquarePen size={18} strokeWidth={1.75} aria-hidden="true" />
        </button>
      </div>

      <label className="chat-search">
        <Search size={15} strokeWidth={1.75} aria-hidden="true" />
        <input
          type="search"
          placeholder="Search chats"
          aria-label="Search chats"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </label>

      <p className="chat-list-label">{filter ? 'Results' : 'Recent'}</p>
      <div className="chat-items">
        {status === 'loading' && <p className="chat-list-note" role="status">Loading conversations…</p>}
        {status === 'error' && (
          <div className="chat-list-note" role="alert">
            Couldn't load your conversations.{' '}
            <button type="button" className="text-button" onClick={onRetry}>Try again</button>
          </div>
        )}
        {status === 'ready' && chats.length === 0 && <p className="chat-list-note">Your chats appear here.</p>}
        {status === 'ready' && chats.length > 0 && shown.length === 0 && (
          <p className="chat-list-note">No chat matches “{query.trim()}”.</p>
        )}
        {shown.map((chat) => (
          <button
            key={chat.id}
            type="button"
            className="chat-item"
            aria-current={chat.id === activeId ? 'page' : undefined}
            disabled={busy}
            onClick={() => onOpen(chat.id)}
            title={chat.title}
          >
            {chat.title}
          </button>
        ))}
      </div>
    </aside>
  );
}
