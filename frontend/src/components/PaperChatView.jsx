import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowLeft, FileText, RotateCcw, Send, ShieldCheck, AlertTriangle, Table2 } from 'lucide-react';
import { Typing } from './Fun';

const SUGGESTIONS = [
  'Which dataset is used?',
  'What method does the paper propose?',
  'What are the main results?',
  'What are the limitations?',
];

/** Citations of the same page become one group: one chip, all of that page's snippets. */
function groupByPage(citations) {
  const groups = [];
  citations.forEach((c) => {
    let g = groups.find((x) => x.page === c.page);
    if (!g) {
      g = { page: c.page, sections: [], snippets: [] };
      groups.push(g);
    }
    if (!g.sections.includes(c.section)) g.sections.push(c.section);
    if (c.snippet && !g.snippets.includes(c.snippet)) g.snippets.push(c.snippet);
  });
  return groups;
}

function errorText(res, body) {
  if (body && typeof body.detail === 'string') return body.detail;
  return `Request failed (${res.status}).`;
}

/** Chat about ONE paper: answers come only from its passages, with [p. N] citations that open the PDF. */
export default function PaperChatView({ paperId, paperTitle, onBack, onOpenPdf }) {
  const [status, setStatus] = useState(null); // /api/chat/status
  const [session, setSession] = useState(null); // { session_id, paper_title, ... }; created with the first question
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState(null);
  const endRef = useRef(null);
  const inputRef = useRef(null);

  const checkStatus = useCallback(() => {
    fetch('/api/chat/status')
      .then((r) => r.json())
      .then(setStatus)
      .catch(() => setStatus({ ready: false, message: 'Could not reach the backend.' }));
  }, []);

  // Opening the page (or "New chat") creates nothing in the database: the session is created
  // when the first question is sent.
  const newChat = () => {
    setError(null);
    setMessages([]);
    setSession(null);
  };

  const createSession = async () => {
    const r = await fetch('/api/chat/sessions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ paper_id: paperId }),
    });
    const body = await r.json().catch(() => null);
    if (!r.ok) throw new Error(errorText(r, body));
    setSession(body);
    return body;
  };

  useEffect(() => {
    checkStatus();
  }, [checkStatus]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, loading]);

  // seconds counter while the local model thinks (answers can take a minute on a laptop CPU)
  useEffect(() => {
    if (!loading) return undefined;
    const t = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [loading]);

  const ask = (question) => {
    const q = question.trim();
    if (!q || loading) return;
    setError(null);
    setInput('');
    setMessages((prev) => [...prev, { id: `local-${Date.now()}`, role: 'user', text: q }]);
    setElapsed(0);
    setLoading(true);
    (session ? Promise.resolve(session) : createSession())
      .then((s) => fetch(`/api/chat/sessions/${s.session_id}/messages`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q }),
      }))
      .then(async (r) => {
        const body = await r.json().catch(() => null);
        if (!r.ok) throw new Error(errorText(r, body));
        setMessages((prev) => [...prev.slice(0, -1), body.question, body.answer]);
      })
      .catch((e) => {
        setMessages((prev) => prev.slice(0, -1)); // the question was not saved; put it back in the box
        setInput(q);
        setError(e.message);
        checkStatus();
      })
      .finally(() => {
        setLoading(false);
        inputRef.current?.focus();
      });
  };

  const title = session?.paper_title || paperTitle || paperId;
  const llmDown = status && !status.ready;

  return (
    <div className="paper-chat">
      <div className="view-head">
        <button className="btn btn-secondary" onClick={onBack}>
          <ArrowLeft size={16} />
          <span>Back</span>
        </button>
        <div className="paper-chat-title">
          <div className="sub">💬 Chat with this paper</div>
          <h3 className="section-title">{title}</h3>
        </div>
        <div className="btn-row">
          <button className="btn btn-secondary btn-sm" onClick={() => onOpenPdf(paperId, title)}>
            <FileText size={14} />
            <span>PDF</span>
          </button>
          <button className="btn btn-secondary btn-sm" onClick={newChat} disabled={loading} title="Start a new chat about this paper">
            <RotateCcw size={14} />
            <span>New chat</span>
          </button>
        </div>
      </div>

      {llmDown && (
        <div className="alert alert-warn">
          <span className="alert-emoji" aria-hidden="true">🔌</span>
          <div>
            <div className="alert-title">The local AI model is not ready</div>
            <p>{status.message || 'Local LLM is not running. Start Ollama and try again.'}</p>
            <button className="btn btn-secondary btn-sm" style={{ marginTop: '0.6rem' }} onClick={checkStatus}>
              Check again
            </button>
          </div>
        </div>
      )}

      <div className="paper-chat-box">
        <div className="chat-messages" aria-live="polite">
          {messages.length === 0 && !loading && (
            <div className="paper-chat-empty">
              <div className="paper-chat-empty-emoji" aria-hidden="true">📄💬</div>
              <p>Ask anything about this paper. Answers come only from its own text, with page numbers you can click.</p>
            </div>
          )}

          {messages.map((m) => (
            <div key={m.id} className={`msg ${m.role}`}>
              <div className="msg-avatar" aria-hidden="true">{m.role === 'user' ? '🙂' : '🤖'}</div>
              <div className="bubble">
                <div className="bubble-text">{m.text}</div>

                {m.role === 'assistant' && m.checks && !m.checks.passed && (
                  <div className="alert alert-warn chat-check-warn">
                    <AlertTriangle size={16} />
                    <div>
                      <div className="alert-title">{m.checks.warning || 'Could not fully verify this answer – check the cited pages.'}</div>
                      <ul>
                        {(m.checks.problems || []).map((p) => <li key={p}>{p}</li>)}
                      </ul>
                    </div>
                  </div>
                )}

                {m.role === 'assistant' && m.checks && m.checks.table_notice && (
                  <div className="chat-table-notice">
                    <Table2 size={14} aria-hidden="true" />
                    <span>{m.checks.table_notice}</span>
                  </div>
                )}

                {m.citations && m.citations.length > 0 && (
                  <div className="cites">
                    <div className="cites-label">📎 Sources in this paper — click a page to open the PDF there</div>
                    <ul className="chat-cite-list">
                      {groupByPage(m.citations).map((g) => (
                        <li key={g.page}>
                          <button
                            className="cite"
                            onClick={() => onOpenPdf(paperId, title, g.page)}
                            title={`Open the PDF at page ${g.page}`}
                          >
                            <FileText size={11} />
                            <span>[p. {g.page}] · {g.sections.join(', ')}</span>
                          </button>
                          {g.snippets.map((snip) => (
                            <span key={snip} className="chat-cite-snippet">“{snip}”</span>
                          ))}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {m.role === 'assistant' && m.checks && (
                  <div className="chat-answer-meta">
                    {m.checks.not_covered
                      ? <span>No relevant passage found in this paper</span>
                      : m.checks.passed
                        ? <span className="verified"><ShieldCheck size={12} /> Checked against the cited pages</span>
                        : <span>Not fully verified</span>}
                    {m.checks.time_seconds != null && <span> · {Math.round(m.checks.time_seconds)} s</span>}
                  </div>
                )}
              </div>
            </div>
          ))}

          {loading && (
            <div className="msg assistant">
              <div className="msg-avatar" aria-hidden="true">🤖</div>
              <div className="bubble" style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                <Typing />
                <span className="muted" style={{ fontSize: '0.82rem' }}>
                  Thinking… {elapsed}s {elapsed > 20 ? '(the local model can take a minute)' : ''}
                </span>
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        {error && (
          <div className="alert alert-error paper-chat-error">
            <span className="alert-emoji" aria-hidden="true">🙈</span>
            <p>{error}</p>
          </div>
        )}

        {messages.length === 0 && !loading && (
          <div className="chat-suggest">
            {SUGGESTIONS.map((s) => (
              <button key={s} className="try-chip" onClick={() => ask(s)} disabled={loading}>
                {s}
              </button>
            ))}
          </div>
        )}

        <form className="chat-input" onSubmit={(e) => { e.preventDefault(); ask(input); }}>
          <input
            ref={inputRef}
            type="text"
            className="search-input"
            placeholder="Ask about this paper…"
            value={input}
            maxLength={500}
            onChange={(e) => setInput(e.target.value)}
            disabled={loading}
            aria-label="Your question about this paper"
          />
          <button type="submit" className="btn btn-primary" disabled={loading || !input.trim()} aria-label="Send question">
            <Send size={16} />
          </button>
        </form>
      </div>
    </div>
  );
}
