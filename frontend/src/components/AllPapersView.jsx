import React, { useState } from 'react';
import { FileText, BookOpen, Search, ArrowRight, ShieldCheck, MessageCircle } from 'lucide-react';

export default function AllPapersView({
  papers,
  onSearchTitle,
  onOpenPdf,
  onOpenSummary,
  onOpenChat
}) {
  const [filterText, setFilterText] = useState("");
  const [year, setYear] = useState(null);

  const years = [...new Set(papers.map((p) => p.publication_year).filter(Boolean))].sort((a, b) => b - a);

  const filtered = papers.filter((p) => {
    if (year && p.publication_year !== year) return false;
    const text = `${p.title} ${p.methodology_summary || ''} ${p.authors || ''}`.toLowerCase();
    return text.includes(filterText.toLowerCase());
  });

  return (
    <div>
      <div className="browse-head">
        <div>
          <h3 className="section-title">📚 The library</h3>
          <div className="section-sub">
            All {papers.length} verified Intrusion Detection papers stored locally.
          </div>
        </div>

        <label className="filter-box">
          <Search size={16} />
          <input
            type="text"
            className="search-input"
            placeholder="Filter by title, model or author…"
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
          />
        </label>
      </div>

      {years.length > 1 && (
        <div className="year-chips" role="group" aria-label="Filter by year">
          <button className={`year-chip ${year === null ? 'active' : ''}`} onClick={() => setYear(null)}>All years</button>
          {years.map((y) => (
            <button key={y} className={`year-chip ${year === y ? 'active' : ''}`} onClick={() => setYear(year === y ? null : y)}>
              {y}
            </button>
          ))}
        </div>
      )}

      {filtered.length === 0 ? (
        <div className="card empty-state">
          <span className="big-emoji">🕵️</span>
          <h3>Nothing matches that</h3>
          <p>Try a broader word like "LSTM", "IoT" or "anomaly".</p>
        </div>
      ) : (
        <div className="paper-grid">
          {filtered.map((paper, i) => (
            <article key={paper.paper_id} className="paper-tile" style={{ animationDelay: `${Math.min(i, 12) * 30}ms` }}>
              <button className="paper-title" onClick={() => onOpenSummary(paper.paper_id)} title="Open quick summary">
                {paper.title}
              </button>
              {paper.authors && <div className="paper-authors">{paper.authors}</div>}
              <p className="paper-summary">
                {paper.methodology_summary || "Deep learning based network flow anomaly detection."}
              </p>
              <div className="paper-meta">
                <span className="meta-pill year">📅 {paper.publication_year || 'N/A'}</span>
                <span className="verified"><ShieldCheck size={13} /> Verified PDF</span>
              </div>

              <div className="paper-tile-foot">
                <button className="btn btn-secondary btn-sm" onClick={() => onOpenPdf(paper.paper_id, paper.title)}>
                  <FileText size={13} />
                  <span>PDF</span>
                </button>
                <button className="btn btn-ghost btn-sm" onClick={() => onOpenSummary(paper.paper_id)}>
                  <BookOpen size={13} />
                  <span>Summary</span>
                </button>
                {onOpenChat && (
                  <button className="btn btn-ghost btn-sm" onClick={() => onOpenChat(paper.paper_id, paper.title)} title="Chat with this paper">
                    <MessageCircle size={13} />
                    <span>Chat</span>
                  </button>
                )}
                <span className="spacer" />
                <button
                  className="btn btn-primary btn-sm"
                  onClick={() => onSearchTitle(paper.title)}
                  title="Show this paper and the papers related to it"
                >
                  <span>Find related</span>
                  <ArrowRight size={13} />
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
