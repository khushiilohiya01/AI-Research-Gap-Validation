import React from 'react';
import { FileText, BookOpen, Check, Plus } from 'lucide-react';

export default function RelatedPapersTable({
  seedPaper,
  relatedPapers,
  selectedPaperIds,
  onToggleSelect,
  onOpenPdf,
  onOpenSummary
}) {
  const count = selectedPaperIds.length;

  let hint = 'Tap ＋ on 2–4 papers to compare them';
  if (count === 1) hint = 'Nice! Pick at least one more';
  if (count >= 2) hint = `${count} picked — ready to compare!`;

  return (
    <div>
      {seedPaper && (
        <div className="seed-card">
          <div className="seed-tag">🌱 Your starting paper · {seedPaper.match_type} match</div>
          <h3 className="seed-title">{seedPaper.title}</h3>
          <div className="meta-row">
            <span className="meta-pill year">📅 {seedPaper.publication_year || 'Year N/A'}</span>
            <span className="meta-pill mono">#{seedPaper.paper_id}</span>
          </div>
          {seedPaper.abstract && (
            <p className="seed-abstract">
              {seedPaper.abstract.length > 320 ? seedPaper.abstract.slice(0, 320) + '…' : seedPaper.abstract}
            </p>
          )}
          <div className="btn-row">
            <button className="btn btn-secondary btn-sm" onClick={() => onOpenPdf(seedPaper.paper_id, seedPaper.title)}>
              <FileText size={14} />
              <span>Read the PDF</span>
            </button>
            <button className="btn btn-primary btn-sm" onClick={() => onOpenSummary(seedPaper.paper_id)}>
              <BookOpen size={14} />
              <span>Quick summary</span>
            </button>
          </div>
        </div>
      )}

      <div className="section-head">
        <div>
          <h3 className="section-title">🧭 Related papers</h3>
          <div className="section-sub">{relatedPapers.length} papers, ranked by how closely they relate</div>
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

      {relatedPapers.length === 0 && (
        <div className="card empty-state">
          <span className="big-emoji">🏝️</span>
          <h3>A lonely island</h3>
          <p>No other papers in the dataset met the relevance bar for this one.</p>
        </div>
      )}

      <div className="paper-list">
        {relatedPapers.map((paper, i) => {
          const isSelected = selectedPaperIds.includes(paper.paper_id);
          const pct = Math.round(paper.relevance_score * 100);
          return (
            <article
              key={paper.paper_id}
              className={`paper-card ${isSelected ? 'selected' : ''}`}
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
                <button className="paper-title" onClick={() => onOpenSummary(paper.paper_id)} title="Open quick summary">
                  {paper.title}
                </button>
                {paper.authors && <div className="paper-authors">{paper.authors}</div>}
                <p className="paper-summary">{paper.methodology_summary}</p>
                <div className="paper-meta">
                  <span className="relevance" title={`Relevance ${pct}%`}>
                    <span className="relevance-bar">
                      <span className="relevance-fill" style={{ width: `${pct}%`, display: 'block' }} />
                    </span>
                    {pct}% match
                  </span>
                  <span className="meta-pill year">📅 {paper.publication_year || 'N/A'}</span>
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
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
