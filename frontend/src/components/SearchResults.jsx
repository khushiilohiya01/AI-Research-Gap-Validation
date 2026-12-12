import React from 'react';
import { FileText, BookOpen, Check, Plus, MessageCircle } from 'lucide-react';

const TYPE_LABELS = { experimental: 'Experimental', survey: 'Survey', dataset: 'Dataset paper' };

export default function SearchResults({
  results,
  meta,
  selectedPaperIds,
  compareLimits = { min_papers: 2, max_papers: 4 },
  onToggleSelect,
  onOpenPdf,
  onOpenSummary,
  onOpenChat
}) {
  const count = selectedPaperIds.length;

  const { min_papers: minPapers, max_papers: maxPapers } = compareLimits;
  let hint = `Tap ＋ on ${minPapers}–${maxPapers} papers to compare them`;
  if (count > 0 && count < minPapers) hint = `Nice! Pick at least ${minPapers - count} more`;
  if (count >= minPapers) hint = `${count} picked — ready to compare!`;

  return (
    <div className="search-results">
      <div className="section-head">
        <div>
          <h3 className="section-title">
            🧭 {meta.total} {meta.total === 1 ? 'paper' : 'papers'}
            {meta.query ? <span className="results-query"> for “{meta.query}”</span> : null}
          </h3>
          <div className="section-sub">{meta.message}</div>
        </div>

        <div className="picker-hint" aria-live="polite">
          <span className="pick-dots" aria-hidden="true">
            {[0, 1, 2, 3].map((i) => (
              <span key={i} className={`pick-dot ${i < count ? 'filled' : ''}`} />
            ))}
          </span>
          <span>{hint}</span>
        </div>
      </div>

      <div className="paper-list">
        {results.map((paper, i) => {
          const isSelected = selectedPaperIds.includes(paper.paper_id);
          const pct = paper.relevance_score == null ? null : Math.floor(paper.relevance_score * 100);
          return (
            <article
              key={paper.paper_id}
              className={`paper-card ${isSelected ? 'selected' : ''} ${paper.exact_title_match ? 'exact' : ''}`}
              style={{ animationDelay: `${Math.min(i, 10) * 40}ms` }}
            >
              <button
                className={`pick-toggle ${isSelected ? 'on' : ''}`}
                onClick={() => onToggleSelect(paper.paper_id)}
                aria-pressed={isSelected}
                aria-label={`${isSelected ? 'Unpick' : 'Pick'} ${paper.title} for comparison`}
                title={isSelected ? 'Picked! Click to remove' : 'Pick for comparison'}
              >
                {isSelected ? <Check size={20} strokeWidth={3} /> : <Plus size={20} />}
              </button>

              <div style={{ minWidth: 0 }}>
                {paper.exact_title_match && <div className="exact-tag">🎯 Exact title match</div>}
                <button className="paper-title" onClick={() => onOpenSummary(paper.paper_id)} title="Open quick summary">
                  {paper.title}
                </button>
                {paper.authors && <div className="paper-authors">{paper.authors}</div>}
                <div className="paper-venue">
                  <span className="meta-pill year">📅 {paper.publication_year || 'N/A'}</span>
                  {paper.venue && <span className="venue-text" title={paper.venue}>{paper.venue}</span>}
                </div>
                {paper.snippet && <p className="paper-summary">{paper.snippet}</p>}
                <div className="paper-meta">
                  {pct != null && !paper.exact_title_match && (
                    <span className="relevance" title={`Relevance score ${pct}%`}>
                      <span className="relevance-bar">
                        <span className="relevance-fill" style={{ width: `${pct}%`, display: 'block' }} />
                      </span>
                      {pct}% match
                    </span>
                  )}
                  {paper.lower_match && (
                    <span className="lower-match-tag" title="Scored below the usual match level; shown because it may still be related">
                      Lower match
                    </span>
                  )}
                  {paper.paper_type && paper.paper_type !== 'experimental' && (
                    <span className={`type-pill ${paper.paper_type}`}>{TYPE_LABELS[paper.paper_type] || paper.paper_type}</span>
                  )}
                  {paper.datasets_used.map((d) => (
                    <span key={d} className="dataset-chip">{d}</span>
                  ))}
                </div>
              </div>

              <div className="paper-actions">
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
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
