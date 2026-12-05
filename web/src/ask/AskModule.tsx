import { useEffect, useRef, useState } from 'react';
import { PanelLeft, PanelRight, SquarePen } from 'lucide-react';
import { useNavigate, useParams } from 'react-router';
import { ApiError, createChat, listChats, loadChat, sendMessage } from '../api';
import type { ChatSummary, Turn } from '../api';
import { ChatList } from './ChatList';
import { ContextPanel } from './ContextPanel';
import { Composer, PendingTurn, TurnView, Welcome } from './Conversation';

const WIDE = '(min-width: 1180px)';

/**
 * Ask: questions on the Anthropic library (the RAG pipeline).
 * URL: /ask for a new chat, /ask/:chatId for a saved one. A new chat gets its id
 * in the browser and is created on the server with its first message.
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
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');
  const [selectedTurnId, setSelectedTurnId] = useState<string | null>(null);
  const [highlight, setHighlight] = useState<number | null>(null);
  const [contextOpen, setContextOpen] = useState(() => window.matchMedia(WIDE).matches);
  const [listOpen, setListOpen] = useState(false);
  const retry = useRef<{ question: string; id: string } | null>(null);
  const input = useRef<HTMLTextAreaElement | null>(null);
  const transcript = useRef<HTMLDivElement>(null);

  const busy = Boolean(pending) || opening;
  const selectedTurn = turns.find((turn) => turn.id === selectedTurnId) ?? turns.at(-1);
  const title = chats.find((chat) => chat.id === activeId)?.title ?? 'New chat';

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

  useEffect(() => {
    const element = transcript.current;
    if (element) element.scrollTop = element.scrollHeight;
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

  async function send(text: string) {
    const prompt = text.trim();
    if (!prompt || busy) return;
    const id = activeId;
    const isNew = !routeId;
    const requestId = retry.current?.question === prompt ? retry.current.id : crypto.randomUUID();
    retry.current = { question: prompt, id: requestId };
    setPending(prompt);
    setQuestion('');
    setError('');
    try {
      if (!chats.some((chat) => chat.id === id)) await createChat(id);
      const turn = await sendMessage(id, prompt, requestId);
      retry.current = null;
      setChats((previous) => [{ id, title: turn.title }, ...previous.filter((chat) => chat.id !== id)]);
      if (shownId.current !== id) return; // the user moved to another chat meanwhile
      setTurns((previous) => (previous.some((existing) => existing.id === turn.id) ? previous : [...previous, turn]));
      setSelectedTurnId(turn.id);
      setHighlight(null);
      if (isNew) {
        navigate(`/ask/${id}`, { replace: true });
        setDraftId(crypto.randomUUID());
      }
    } catch (failure) {
      if (shownId.current !== id) return;
      setQuestion(prompt);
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
      setPending('');
      input.current?.focus();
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
          <h2 title={title}>{title}</h2>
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
            {error ? <p className="column error" role="alert">{error}</p> : <Welcome onAsk={send} />}
          </div>
        ) : (
          <div className="transcript" ref={transcript}>
            <div className="column turns">
              {opening && <p className="thinking" role="status">Opening conversation…</p>}
              {turns.map((turn) => (
                <TurnView
                  key={turn.id}
                  turn={turn}
                  showingContext={contextOpen && selectedTurn?.id === turn.id}
                  onShowContext={(number) => showContext(turn.id, number)}
                />
              ))}
              {pending && <PendingTurn question={pending} />}
            </div>
          </div>
        )}

        <div className="column composer-area">
          {error && !empty && <p className="error" role="alert">{error}</p>}
          <Composer value={question} busy={busy} inputRef={input} onChange={setQuestion} onSend={() => send(question)} />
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
