import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { PanelLeft, PanelRight, Pencil, SquarePen, Trash2 } from 'lucide-react';
import { useNavigate, useParams } from 'react-router';
import { ApiError, createChat, deleteChat, listChats, loadChat, renameChat, streamMessage } from '../api';
import type { ChatSummary, Turn } from '../api';
import { ChatList } from './ChatList';
import { ContextPanel } from './ContextPanel';
import { Composer, PendingTurn, TurnView, Welcome } from './Conversation';
import type { Pending } from './Conversation';

const WIDE = '(min-width: 1180px)';

/**
 * Ask: questions on the Anthropic library (the RAG pipeline).
 * URL: /ask for a new chat, /ask/:chatId for a saved one. A new chat gets its id
 * in the browser and is created on the server with its first message.
 * Answers stream in as they are written; stopping one saves nothing.
 */
export function AskModule() {
  const { chatId: routeId } = useParams();
  const navigate = useNavigate();
  const [draftId, setDraftId] = useState(() => crypto.randomUUID());
  const activeId = routeId ?? draftId;
  const shownId = useRef<string | null>(null); // the chat whose turns are on screen

  const [chats, setChats] = useState<ChatSummary[]>([]);
  const [chatsStatus, setChatsStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [chatsAttempt, setChatsAttempt] = useState(0);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [opening, setOpening] = useState(false);
  const [question, setQuestion] = useState('');
  const [pending, setPending] = useState<Pending | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [selectedTurnId, setSelectedTurnId] = useState<string | null>(null);
  const [highlight, setHighlight] = useState<number | null>(null);
  const [contextOpen, setContextOpen] = useState(() => window.matchMedia(WIDE).matches);
  const [listOpen, setListOpen] = useState(false);
  const [renaming, setRenaming] = useState<string | null>(null); // the title being edited
  const retry = useRef<{ question: string; id: string } | null>(null);
  const stopper = useRef<AbortController | null>(null);
  const input = useRef<HTMLTextAreaElement | null>(null);
  const transcript = useRef<HTMLDivElement>(null);

  const busy = Boolean(pending) || opening;
  const saved = chats.find((chat) => chat.id === activeId);
  const title = saved?.title ?? 'New chat';
  // While regenerating, the answer being replaced is hidden behind the new one.
  const shownTurns = pending?.regenerate ? turns.slice(0, -1) : turns;
  // The answer being written counts as a turn for the context panel.
  const liveTurn: Turn | undefined = pending
    ? { id: 'pending', question: pending.question, answer: pending.text, sources: pending.sources, searches: pending.searches }
    : undefined;
  const selectedTurn = turns.find((turn) => turn.id === selectedTurnId) ?? liveTurn ?? turns.at(-1);

  useEffect(() => {
    const controller = new AbortController();
    setChatsStatus('loading');
    listChats(controller.signal)
      .then((loaded) => { setChats(loaded); setChatsStatus('ready'); })
      .catch(() => { if (!controller.signal.aborted) setChatsStatus('error'); });
    return () => controller.abort();
  }, [chatsAttempt]);

  // Follow the URL: show a new draft, or load the saved chat it names.
  useEffect(() => {
    if (activeId === shownId.current) return;
    shownId.current = activeId;
    retry.current = null;
    setError('');
    setNotice('');
    setRenaming(null);
    setSelectedTurnId(null);
    setHighlight(null);
    setQuestion('');
    if (!routeId) {
      setTurns([]);
      input.current?.focus();
      return;
    }
    const controller = new AbortController();
    setOpening(true);
    setTurns([]);
    loadChat(routeId, controller.signal)
      .then((chat) => setTurns(chat.turns))
      .catch(() => { if (!controller.signal.aborted) setError("Couldn't open this conversation."); })
      .finally(() => { if (!controller.signal.aborted) setOpening(false); });
    return () => {
      controller.abort();
      shownId.current = null; // a cancelled load must run again (React strict mode, fast navigation)
      setOpening(false);
    };
  }, [activeId, routeId]);

  // Leaving the module stops an answer in progress.
  useEffect(() => () => stopper.current?.abort(), []);

  // Follow the answer as it grows, unless the reader scrolled up to read.
  useEffect(() => {
    const element = transcript.current;
    if (!element) return;
    const nearBottom = element.scrollHeight - element.scrollTop - element.clientHeight < 160;
    if (!pending?.text || nearBottom) element.scrollTop = element.scrollHeight;
  }, [turns.length, pending, opening]);

  function openChat(id: string) {
    setListOpen(false);
    if (!busy && id !== activeId) navigate(`/ask/${id}`);
  }

  function newChat() {
    setListOpen(false);
    if (busy) return;
    if (routeId) navigate('/ask');
    else input.current?.focus();
  }

  function showContext(turnId: string, number: number | null) {
    setSelectedTurnId(turnId);
    setHighlight(number);
    setContextOpen(true);
  }

  async function send(text: string, regenerate = false) {
    const prompt = text.trim();
    if (!prompt || busy) return;
    const id = activeId;
    const isNew = !routeId;
    const requestId = !regenerate && retry.current?.question === prompt ? retry.current.id : crypto.randomUUID();
    retry.current = regenerate ? null : { question: prompt, id: requestId };
    const controller = new AbortController();
    stopper.current = controller;
    setPending({ question: prompt, stage: 'understanding', text: '', searches: [], sources: [], regenerate });
    if (!regenerate) setQuestion('');
    setError('');
    setNotice('');
    setSelectedTurnId(null);
    setHighlight(null);
    try {
      if (!chats.some((chat) => chat.id === id)) await createChat(id);
      const turn = await streamMessage(
        id,
        { question: prompt, request_id: requestId, regenerate },
        (event) => setPending((current) => {
          if (!current) return current;
          if (event.type === 'status') return { ...current, stage: event.stage };
          if (event.type === 'plan') return { ...current, searches: event.searches, sources: event.sources };
          return { ...current, text: current.text + event.text };
        }),
        controller.signal,
      );
      retry.current = null;
      setChats((previous) => [{ id, title: turn.title }, ...previous.filter((chat) => chat.id !== id)]);
      if (shownId.current !== id) return; // the user moved to another chat meanwhile
      setTurns((previous) => {
        if (previous.some((existing) => existing.id === turn.id)) return previous;
        return regenerate ? [...previous.slice(0, -1), turn] : [...previous, turn];
      });
      setSelectedTurnId(turn.id);
      if (isNew) {
        navigate(`/ask/${id}`, { replace: true });
        setDraftId(crypto.randomUUID());
      }
    } catch (failure) {
      if (shownId.current !== id) return;
      if (controller.signal.aborted) {
        // Stopped by the user: the server saved nothing, so the question goes back in the box.
        retry.current = null;
        if (!regenerate) setQuestion(prompt);
        setNotice(regenerate ? 'Stopped. The previous answer is kept.' : 'Stopped. Nothing was saved.');
        return;
      }
      if (!regenerate) setQuestion(prompt);
      if (failure instanceof ApiError && failure.status === 409) {
        try {
          setTurns((await loadChat(id)).turns);
          setError('This conversation changed in another tab. Review it and send your question again.');
        } catch {
          setError("Couldn't refresh this conversation.");
        }
      } else {
        setError(failure instanceof ApiError ? failure.message : "Couldn't reach Lighthouse. Check that the API is running and try again.");
      }
    } finally {
      stopper.current = null;
      setPending(null);
      input.current?.focus();
    }
  }

  async function saveTitle(event?: FormEvent) {
    event?.preventDefault();
    const next = renaming?.trim();
    setRenaming(null);
    if (!next || !saved || next === saved.title) return;
    try {
      const renamed = await renameChat(saved.id, next);
      setChats((previous) => previous.map((chat) => (chat.id === renamed.id ? renamed : chat)));
    } catch {
      setError("Couldn't rename this conversation.");
    }
  }

  async function removeChat() {
    if (!saved || busy) return;
    if (!window.confirm(`Delete “${saved.title}”? Its messages are deleted too. This can't be undone.`)) return;
    try {
      await deleteChat(saved.id);
      setChats((previous) => previous.filter((chat) => chat.id !== saved.id));
      navigate('/ask');
    } catch {
      setError("Couldn't delete this conversation.");
    }
  }

  const empty = turns.length === 0 && !pending && !opening;

  return (
    <div className={contextOpen ? 'ask has-context' : 'ask'}>
      <ChatList
        chats={chats}
        status={chatsStatus}
        activeId={activeId}
        busy={busy}
        open={listOpen}
        onOpen={openChat}
        onNewChat={newChat}
        onRetry={() => setChatsAttempt((attempt) => attempt + 1)}
      />
      {listOpen && <button type="button" className="scrim scrim-list" aria-label="Close conversations" onClick={() => setListOpen(false)} />}

      <main className="conversation">
        <header className="conversation-bar">
          <button
            type="button"
            className="icon-button only-narrow"
            aria-label="Conversations"
            aria-controls="chat-list"
            aria-expanded={listOpen}
            onClick={() => setListOpen(!listOpen)}
          >
            <PanelLeft size={18} strokeWidth={1.75} aria-hidden="true" />
          </button>
          {renaming !== null ? (
            <form className="rename" onSubmit={saveTitle}>
              <input
                autoFocus
                aria-label="Conversation title"
                value={renaming}
                maxLength={120}
                onFocus={(event) => event.currentTarget.select()}
                onChange={(event) => setRenaming(event.target.value)}
                onBlur={() => saveTitle()}
                onKeyDown={(event) => { if (event.key === 'Escape') setRenaming(null); }}
              />
            </form>
          ) : (
            <h2 title={title}>{title}</h2>
          )}
          {saved && renaming === null && (
            <>
              <button type="button" className="icon-button" aria-label="Rename" data-tooltip="Rename" onClick={() => setRenaming(saved.title)}>
                <Pencil size={16} strokeWidth={1.75} aria-hidden="true" />
              </button>
              <button type="button" className="icon-button" aria-label="Delete" data-tooltip="Delete" onClick={removeChat} disabled={busy}>
                <Trash2 size={16} strokeWidth={1.75} aria-hidden="true" />
              </button>
            </>
          )}
          <button type="button" className="icon-button only-narrow" aria-label="New chat" onClick={newChat} disabled={busy}>
            <SquarePen size={18} strokeWidth={1.75} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="icon-button"
            aria-label="Context"
            aria-controls="context-panel"
            aria-pressed={contextOpen}
            data-tooltip="Context"
            onClick={() => setContextOpen(!contextOpen)}
          >
            <PanelRight size={18} strokeWidth={1.75} aria-hidden="true" />
          </button>
        </header>

        {empty ? (
          <div className="transcript is-empty">
            {error ? <p className="column error" role="alert">{error}</p> : <Welcome onAsk={(example) => send(example)} />}
          </div>
        ) : (
          <div className="transcript" ref={transcript}>
            <div className="column turns">
              {opening && <p className="thinking" role="status">Opening conversation…</p>}
              {shownTurns.map((turn, index) => (
                <TurnView
                  key={turn.id}
                  turn={turn}
                  showingContext={contextOpen && selectedTurn?.id === turn.id}
                  onShowContext={(number) => showContext(turn.id, number)}
                  onRegenerate={!busy && index === turns.length - 1 ? () => send(turn.question, true) : undefined}
                />
              ))}
              {pending && <PendingTurn pending={pending} onCite={(number) => showContext('pending', number)} />}
            </div>
          </div>
        )}

        <div className="column composer-area">
          {error && !empty && <p className="error" role="alert">{error}</p>}
          {notice && <p className="notice" role="status">{notice}</p>}
          <Composer
            value={question}
            busy={busy}
            streaming={Boolean(pending)}
            inputRef={input}
            onChange={setQuestion}
            onSend={() => send(question)}
            onStop={() => stopper.current?.abort()}
          />
          <p className="composer-hint">Answers come from Anthropic articles and cite them. Enter to send, Shift + Enter for a new line.</p>
        </div>
      </main>

      {contextOpen && (
        <>
          <button type="button" className="scrim scrim-context" aria-label="Close context" onClick={() => setContextOpen(false)} />
          <ContextPanel turn={selectedTurn} highlight={highlight} onClose={() => setContextOpen(false)} />
        </>
      )}
    </div>
  );
}
