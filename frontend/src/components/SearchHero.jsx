import React, { useState } from 'react';
import { Search, Loader2, ArrowRight, Shuffle } from 'lucide-react';

const SAMPLE_TITLES = [
  "An Anomaly-Based Deep Learning Model for Detecting Known and Zero-Day Attacks in Network Traffic",
  "Towards DDoS attack detection using deep learning approach",
  "Network Anomaly Intrusion Detection Based on Deep Learning Approach",
  "MLIDS22- IDS Design by Applying Hybrid CNN-LSTM Model on Mixed-Datasets",
  "Hybrid CNN-LSTM Deep Learning Model for Security Risk Detection in Industrial Internet of Things (IIoT) Networks"
];

const JOURNEY = [
  { emoji: '🔍', tint: 'var(--primary-soft)', title: 'Find a paper', text: 'Type any title from the dataset and we pull up its closest relatives.', tab: 'search' },
  { emoji: '⚖️', tint: 'var(--primary-soft)', title: 'Pick & compare', text: 'Tap 2–4 papers to line up methods, results and limits side by side.', tab: 'search' },
  { emoji: '🧪', tint: 'var(--primary-soft)', title: 'Validate a gap', text: 'Check whether a limitation was solved by later research.', tab: 'gap-validation' },
  { emoji: '🤖', tint: 'var(--primary-soft)', title: 'Ask the bot', text: 'Chat with every paper at once — answers come with citations.', tab: 'chat' },
];

export default function SearchHero({ onSearch, isLoading, papers = [], hasResults, onGoTo, onOpenChat }) {
  const [titleInput, setTitleInput] = useState("");

  const handleSubmit = (e) => {
    e.preventDefault();
    if (titleInput.trim()) {
      onSearch(titleInput.trim());
    }
  };

  const handleSelectSample = (sample) => {
    setTitleInput(sample);
    onSearch(sample);
  };

  const handleSurprise = () => {
    const pool = papers.length ? papers.map((p) => p.title) : SAMPLE_TITLES;
    handleSelectSample(pool[Math.floor(Math.random() * pool.length)]);
  };

  const handleJourney = (step) => {
    if (step.tab === 'chat') onOpenChat();
    else if (step.tab === 'search') document.getElementById('hero-search')?.focus();
    else onGoTo(step.tab);
  };

  return (
    <section className="hero">
      {!hasResults && <div className="hero-kicker">✨ Grounded in real IDS papers — no made-up citations</div>}
      <h2 className="hero-title">
        What research are you <span className="hero-highlight">curious</span> about?
      </h2>
      {!hasResults && (
        <p className="hero-sub">
          Drop in a paper title. We'll find related work, help you compare it, and check
          whether its research gaps have been closed since.
        </p>
      )}

      <form onSubmit={handleSubmit} className="search-box">
        <Search size={20} aria-hidden="true" />
        <input
          type="text"
          id="hero-search"
          className="search-input"
          placeholder="e.g. Towards DDoS attack detection using deep learning approach"
          value={titleInput}
          onChange={(e) => setTitleInput(e.target.value)}
          disabled={isLoading}
          aria-label="Research paper title search"
        />
        <button
          type="submit"
          className="btn btn-primary"
          disabled={isLoading || !titleInput.trim()}
        >
          {isLoading ? (
            <>
              <Loader2 size={16} className="animate-spin" />
              <span>Digging…</span>
            </>
          ) : (
            <>
              <span>Let's go</span>
              <ArrowRight size={16} />
            </>
          )}
        </button>
      </form>

      <div className="try-row">
        <span className="try-label">Try one:</span>
        {SAMPLE_TITLES.slice(0, 3).map((sample) => (
          <button
            key={sample}
            className="try-chip"
            onClick={() => handleSelectSample(sample)}
            disabled={isLoading}
            title={sample}
          >
            {sample.length > 38 ? sample.slice(0, 38) + '…' : sample}
          </button>
        ))}
        <button className="try-chip surprise" onClick={handleSurprise} disabled={isLoading}>
          <Shuffle size={12} style={{ verticalAlign: '-1px', marginRight: 4 }} />
          Surprise me
        </button>
      </div>

      {!hasResults && !isLoading && (
        <div className="journey">
          {JOURNEY.map((step, i) => (
            <button key={step.title} className="journey-card" onClick={() => handleJourney(step)}>
              <span className="journey-num">{i + 1}</span>
              <div className="journey-emoji" style={{ background: step.tint }}>{step.emoji}</div>
              <h4>{step.title}</h4>
              <p>{step.text}</p>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
