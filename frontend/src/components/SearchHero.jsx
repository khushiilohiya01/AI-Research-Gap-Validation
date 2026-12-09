import React from 'react';
import { Search, Loader2, ArrowRight, Shuffle } from 'lucide-react';
import SearchFilters, { hasActiveFilters } from './SearchFilters';

const SAMPLE_TOPICS = [
  "zero-day attack detection",
  "federated learning",
  "DDoS detection in SDN",
  "explainable intrusion detection",
  "IoT botnet",
];

const JOURNEY = [
  { emoji: '🔍', tint: 'var(--primary-soft)', title: 'Find papers', text: 'Search a topic, a title or an author, and narrow it down with filters.', tab: 'search' },
  { emoji: '⚖️', tint: 'var(--primary-soft)', title: 'Pick & compare', text: 'Tap {range} papers to line up methods, results and limits side by side.', tab: 'search' },
  { emoji: '🧪', tint: 'var(--primary-soft)', title: 'Validate a gap', text: 'Check whether a limitation was solved by later research.', tab: 'gap-validation' },
  { emoji: '🤖', tint: 'var(--primary-soft)', title: 'Ask the bot', text: 'Chat with every paper at once — answers come with citations.', tab: 'chat' },
];

export default function SearchHero({
  onSearch, isLoading, papers = [], hasResults, onGoTo, onOpenChat,
  filters, filterOptions, onFiltersChange, queryText, onQueryTextChange,
  compareLimits = { min_papers: 2, max_papers: 4 }
}) {
  // the search box text lives in App, so filter changes search for what is typed here
  const titleInput = queryText;
  const setTitleInput = onQueryTextChange;
  const canSearch = Boolean(titleInput.trim()) || hasActiveFilters(filters);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (canSearch) {
      onSearch(titleInput.trim());
    }
  };

  const handleSelectSample = (sample) => {
    setTitleInput(sample);
    onSearch(sample);
  };

  const handleSurprise = () => {
    const pool = papers.length ? papers.map((p) => p.title) : SAMPLE_TOPICS;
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
          Search a topic, a paper title or an author. Filter by year, dataset or paper type,
          compare what you find, and check whether research gaps have been closed since.
        </p>
      )}

      <form onSubmit={handleSubmit} className="search-box">
        <Search size={20} aria-hidden="true" />
        <input
          type="text"
          id="hero-search"
          className="search-input"
          placeholder="Topic, title or author — e.g. zero-day attack detection"
          value={titleInput}
          onChange={(e) => setTitleInput(e.target.value)}
          aria-label="Search papers by topic, title or author"
        />
        <button
          type="submit"
          className="btn btn-primary"
          disabled={isLoading || !canSearch}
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

      <SearchFilters filters={filters} options={filterOptions} onChange={onFiltersChange} disabled={isLoading} />

      <div className="try-row">
        <span className="try-label">Try one:</span>
        {SAMPLE_TOPICS.slice(0, 4).map((sample) => (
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
              <p>{step.text.replace('{range}', `${compareLimits.min_papers}–${compareLimits.max_papers}`)}</p>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
