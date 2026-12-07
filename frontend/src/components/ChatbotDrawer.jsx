import React, { useState, useRef, useEffect } from 'react';
import { X, Send, FileText, RotateCcw } from 'lucide-react';
import StatusBadge from './StatusBadge';
import { Typing, useQuip } from './Fun';

const SUGGESTED_PROMPTS = [
  "Which papers use the CICIDS2017 dataset?",
  "Federated learning for intrusion detection",
  "Explainable intrusion detection",
  "Has the high computational overhead of CNN-LSTM been overcome?",
];

const QUIPS = [
  'Searching the papers',
  'Finding the best passages',
  'Matching pages',
];

const GREETING = {
  role: 'assistant',
  text: "Hi there! 👋 Ask about a topic, method or dataset and I'll find the most relevant passages across the papers, quoted exactly with their page numbers.\n\nYou can also give me a research limitation and I'll check whether later papers addressed it.",
  citations: [],
  classification: null
};

export default function ChatbotDrawer({ isOpen, onClose, onOpenPdf, indexedCount }) {
  const [messages, setMessages] = useState([GREETING]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [conversationId, setConversationId] = useState(null);
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);
  const quip = useQuip(QUIPS, loading, 1800);

  useEffect(() => {
    if (isOpen) {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, isOpen, loading]);

  useEffect(() => {
    if (isOpen) inputRef.current?.focus();
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isOpen, onClose]);

  const sendMessage = (textToSend) => {
    const userText = textToSend.trim();
    if (!userText || loading) return;

    setInput('');
    setMessages((prev) => [...prev, { role: 'user', text: userText }]);
    setLoading(true);

    fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        conversation_id: conversationId,
        question: userText
      })
    })
      .then((res) => {
        if (!res.ok) throw new Error("Chat request failed");
        return res.json();
      })
      .then((data) => {
        if (data.conversation_id) setConversationId(data.conversation_id);
        setMessages((prev) => [
          ...prev,
          {
            role: 'assistant',
            text: data.answer,
            citations: data.citations || [],
            hasSufficientEvidence: data.has_sufficient_evidence,
            classification: data.classification || null,
            addressedAspects: data.addressed_aspects || [],
            unresolvedAspects: data.unresolved_aspects || []
          }
        ]);
        setLoading(false);
      })
      .catch((err) => {
        setMessages((prev) => [
          ...prev,
          {
            role: 'assistant',
            text: `Oops, I couldn't reach the research engine 😓 (${err.message}). Is the backend running?`,
            citations: []
          }
        ]);
        setLoading(false);
      });
  };

  const handleSend = (e) => {
    e.preventDefault();
    sendMessage(input);
  };

  const handleReset = () => {
    setMessages([GREETING]);
    setConversationId(null);
  };

  if (!isOpen) return null;

  const onlyGreeting = messages.length === 1;

  return (
    <div className="chat-drawer" role="dialog" aria-label="Research assistant chat">
      <div className="chat-header">
        <div className="who">
          <div className="bot-avatar" aria-hidden="true">🤖</div>
          <div>
            <h4>Research Buddy</h4>
            <div className="sub"><span className="online-dot" /> Knows all {indexedCount || ''} papers</div>
          </div>
        </div>

        <div className="btn-row" style={{ gap: '0.4rem' }}>
          <button className="icon-btn" onClick={handleReset} aria-label="Start a new chat" title="New chat">
            <RotateCcw size={15} />
          </button>
          <button className="icon-btn" onClick={onClose} aria-label="Close chat">
            <X size={16} />
          </button>
        </div>
      </div>

      <div className="chat-messages" aria-live="polite">
        {messages.map((m, idx) => (
          <div key={idx} className={`msg ${m.role}`}>
            <div className="msg-avatar" aria-hidden="true">{m.role === 'user' ? '🙂' : '🤖'}</div>
            <div className="bubble">
              {m.classification && <div><StatusBadge status={m.classification} /></div>}

              <div className="bubble-text">{m.text}</div>

              {m.citations && m.citations.length > 0 && (
                <div className="cites">
                  <div className="cites-label">📎 Sources: hover to see the exact quote, click to open the PDF</div>
                  <div className="cites-list">
                    {m.citations.map((c, cIdx) => (
                      <button
                        key={cIdx}
                        className="cite"
                        onClick={() => onOpenPdf(c.paper_id, c.title)}
                        title={`"${c.quote}"\n\n${c.title}, page ${c.page_number}`}
                      >
                        <FileText size={11} />
                        <span>
                          {c.title.length > 26 ? c.title.slice(0, 26) + '…' : c.title} · {c.year || 'N/A'} · p.{c.page_number}
                        </span>
                      </button>
                    ))}
                  </div>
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
              <span className="muted" style={{ fontSize: '0.82rem' }}>{quip}…</span>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {(onlyGreeting || !loading) && (
        <div className="chat-suggest">
          {SUGGESTED_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              className="try-chip"
              onClick={() => sendMessage(prompt)}
              disabled={loading}
              title={prompt}
            >
              {prompt.length > 34 ? prompt.slice(0, 34) + '…' : prompt}
            </button>
          ))}
        </div>
      )}

      <form onSubmit={handleSend} className="chat-input">
        <input
          ref={inputRef}
          type="text"
          className="search-input"
          placeholder="Ask away, or paste a limitation…"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={loading}
        />
        <button
          type="submit"
          className="btn btn-primary"
          disabled={loading || !input.trim()}
          aria-label="Send message"
        >
          <Send size={16} />
        </button>
      </form>
    </div>
  );
}
