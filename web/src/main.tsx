import { StrictMode, useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import Markdown from 'react-markdown';
import { ApiError, createChat, listChats, loadChat, sendMessage } from './api';
import type { ChatSummary, Turn } from './api';
import { groupSources, SourceDocuments, SourceLinks, Sources } from './Sources';
import './styles.css';

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 18) return 'Good afternoon';
  return 'Good evening';
}

function Workspace() {
  const [chatId, setChatId] = useState<string>(() => crypto.randomUUID());
  const [chats, setChats] = useState<ChatSummary[]>([]);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [loadingChat, setLoadingChat] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState('');
  const [historyAttempt, setHistoryAttempt] = useState(0);
  const retry = useRef<{ question: string; id: string } | null>(null);
  const [question, setQuestion] = useState('');
  const [pendingQuestion, setPendingQuestion] = useState('');
  const [error, setError] = useState('');
  const [sourceTurnId, setSourceTurnId] = useState<string | null>(null);
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const [navigationOpen, setNavigationOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const pendingTurn = useRef<HTMLDivElement>(null);

  const sourceTurn = turns.find((turn) => turn.id === sourceTurnId) ?? turns.at(-1);
  const sources = groupSources(sourceTurn?.sources ?? []);
  const hasConversation = turns.length > 0 || Boolean(pendingQuestion);
  const busy = Boolean(pendingQuestion) || loadingChat;

  useEffect(() => {
    const controller = new AbortController();
    listChats(controller.signal)
      .then((loaded) => { if (!controller.signal.aborted) setChats(loaded); })
      .catch(() => {
        if (!controller.signal.aborted) setHistoryError('Could not load your conversations.');
      })
      .finally(() => { if (!controller.signal.aborted) setHistoryLoading(false); });
    return () => controller.abort();
  }, [historyAttempt]);

  useEffect(() => {
    if (pendingQuestion) pendingTurn.current?.scrollIntoView({ block: 'start' });
  }, [pendingQuestion]);

  function selectChat(id: string, messages: Turn[] = []) {
    setChatId(id);
    setTurns(messages);
    retry.current = null;
    setQuestion('');
    setError('');
    setSourceTurnId(null);
    setSourcesOpen(false);
    setNavigationOpen(false);
  }

  async function openChat(id: string) {
    if (busy || id === chatId) {
      setNavigationOpen(false);
      return;
    }
    setLoadingChat(true);
    setError('');
    setNavigationOpen(false);
    try {
      const chat = await loadChat(id);
      selectChat(chat.id, chat.turns);
    } catch {
      setError('Could not open this conversation.');
    } finally {
      setLoadingChat(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const prompt = question.trim();
    if (!prompt || busy || historyLoading) return;

    const requestId = retry.current?.question === prompt ? retry.current.id : crypto.randomUUID();
    retry.current = { question: prompt, id: requestId };
    setPendingQuestion(prompt);
    setQuestion('');
    setError('');
    try {
      if (!chats.some((chat) => chat.id === chatId)) {
        await createChat(chatId);
      }
      const turn = await sendMessage(chatId, prompt, requestId);
      setTurns((previous) => previous.some(({ id }) => id === turn.id) ? previous : [...previous, turn]);
      setChats((previous) => [
        { id: chatId, title: turns[0]?.question.slice(0, 120) ?? prompt.slice(0, 120) },
        ...previous.filter((chat) => chat.id !== chatId),
      ]);
      setSourceTurnId(turn.id);
      retry.current = null;
    } catch (failure) {
      setQuestion(prompt);
      if (failure instanceof ApiError && failure.status === 409) {
        try {
          const chat = await loadChat(chatId);
          setTurns(chat.turns);
          setSourceTurnId(null);
          setError('This conversation was updated. Review the messages and send your question again.');
        } catch {
          setError('Could not refresh this conversation.');
        }
      } else {
        setError(failure instanceof ApiError ? failure.message : 'Could not reach Lighthouse. Please try again.');
      }
    } finally {
      setPendingQuestion('');
    }
  }

  return (
    <div className="shell">
      <aside id="navigation" className={navigationOpen ? 'sidebar is-open' : 'sidebar'} aria-label="Workspace navigation">
        <div className="brand">
          <img src="/lighthouse.svg" width="44" height="44" alt="" />
          <span>Lighthouse Lab</span>
        </div>
        <button
          className="new-chat"
          type="button"
          onClick={() => { selectChat(crypto.randomUUID()); input.current?.focus(); }}
          disabled={busy}
        >
          <span aria-hidden="true">+</span> New chat
        </button>
        <div className="history">
          <h2>Conversations</h2>
          {historyLoading && <p role="status">Loading conversations…</p>}
          {historyError && (
            <>
              <p role="alert">{historyError}</p>
              <button className="history-item" type="button" disabled={busy} onClick={() => {
                setHistoryError('');
                setHistoryLoading(true);
                setHistoryAttempt((attempt) => attempt + 1);
              }}>Retry</button>
            </>
          )}
          {!historyLoading && !historyError && chats.length === 0 && <p>Your chats will appear here.</p>}
          {chats.map((chat) => (
            <button
              className="history-item"
              key={chat.id}
              type="button"
              aria-current={chat.id === chatId ? 'true' : undefined}
              onClick={() => openChat(chat.id)}
              disabled={busy}
            >
              {chat.title}
            </button>
          ))}
        </div>
        <img className="sidebar-art" src="/lighthouse-coast.jpg" alt="" />
      </aside>

      <header className="masthead">
        <button
          className="toolbar-button menu"
          type="button"
          aria-controls="navigation"
          aria-expanded={navigationOpen}
          onClick={() => { setNavigationOpen(!navigationOpen); setSourcesOpen(false); }}
        >
          Chats
        </button>
        <h1>Conversation</h1>
        <button
          className="toolbar-button mobile-sources"
          type="button"
          aria-controls="source-panel"
          aria-expanded={sourcesOpen}
          onClick={() => { setSourcesOpen(!sourcesOpen); setNavigationOpen(false); }}
        >
          Documents
        </button>
      </header>

      <main className={hasConversation ? 'chat active' : 'chat'}>
        {hasConversation ? (
          <section className="transcript" aria-label="Conversation">
            <div className="column turns" key={chatId}>
              {turns.map((turn) => {
                const documents = groupSources(turn.sources);
                return (
                  <article className="turn" key={turn.id}>
                    <p className="question">{turn.question}</p>
                    <div className="assistant">
                      <img src="/lighthouse.svg" width="36" height="36" alt="" />
                      <div className="answer" aria-label="Lighthouse response">
                        <Markdown>{turn.answer}</Markdown>
                        {documents.length > 0 && (
                          <footer className="answer-sources">
                            <h3>Sources</h3>
                            <SourceLinks documents={documents} />
                            <details
                              className="inline-sources"
                              onToggle={(event) => {
                                if (event.currentTarget.open) setSourceTurnId(turn.id);
                              }}
                            >
                              <summary className="sources-toggle">
                                Show passages · {turn.sources.length}
                              </summary>
                              <Sources documents={documents} />
                            </details>
                          </footer>
                        )}
                      </div>
                    </div>
                  </article>
                );
              })}
              {pendingQuestion && (
                <div className="turn" ref={pendingTurn}>
                  <p className="question">{pendingQuestion}</p>
                  <p className="pending" role="status">Searching and preparing a response…</p>
                </div>
              )}
            </div>
          </section>
        ) : (
          <div className="welcome">
            <img src="/lighthouse.svg" width="58" height="58" alt="" />
            <h2>{greeting()}</h2>
          </div>
        )}

        <form className="column composer" onSubmit={submit}>
          <div className="composer-row">
            <input
              ref={input}
              aria-label="Ask anything"
              type="text"
              placeholder="Ask anything…"
              value={question}
              maxLength={4000}
              readOnly={busy}
              onChange={(event) => setQuestion(event.target.value)}
            />
            <button type="submit" disabled={busy || historyLoading || !question.trim()}>Send</button>
          </div>
          {loadingChat && <p role="status">Opening conversation…</p>}
          {error && <p className="error" role="alert">{error}</p>}
        </form>
      </main>

      <aside id="source-panel" className={sourcesOpen ? 'source-panel is-open' : 'source-panel'} aria-labelledby="source-title">
        <div className="source-header">
          <h2 id="source-title">Original documents{sources.length > 0 && <span>{sources.length}</span>}</h2>
          <button className="toolbar-button mobile-sources" type="button" onClick={() => setSourcesOpen(false)}>Close</button>
        </div>
        {sourceTurn && <p className="source-question">{sourceTurn.question}</p>}
        {sources.length ? (
<SourceDocuments documents={sources} />
        ) : (
          <p className="source-empty">{sourceTurn ? 'No documents were retrieved.' : 'Documents appear here after a response.'}</p>
        )}
      </aside>
    </div>
  );
}

const root = document.getElementById('root');
if (!root) throw new Error('Missing application root');

createRoot(root).render(<StrictMode><Workspace /></StrictMode>);
