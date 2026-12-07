import React, { useEffect, useState } from 'react';
import { X, FileText, Sparkles } from 'lucide-react';
import { LoadingBlock } from './Fun';

const QUIPS = [
  'Skimming the abstract…',
  'Pulling out the methodology…',
  'Finding the numbers that matter…',
  'Tagging each claim with its page…',
];

const TILES = [
  { key: 'research_problem', emoji: '❓', title: 'The problem', tint: 'tint-neutral' },
  { key: 'methodology', emoji: '🛠️', title: 'How they did it', tint: 'tint-neutral' },
  { key: 'dataset', emoji: '🗂️', title: 'Datasets', tint: 'tint-neutral' },
  { key: 'experimental_setup', emoji: '🔬', title: 'Experimental setup', tint: 'tint-neutral' },
  { key: 'reported_results', emoji: '📈', title: 'Results', tint: 'tint-neutral' },
  { key: 'limitations', emoji: '🧱', title: 'Limitations', tint: 'tint-neutral', validate: true },
  { key: 'future_scope', emoji: '🔮', title: 'Future scope', tint: 'tint-neutral', validate: true },
];

export default function PaperSummaryModal({ paperId, onClose, onOpenPdf, onStartGapValidation }) {
  const [summaryData, setSummaryData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!paperId) return;
    setLoading(true);
    setError(null);

    fetch(`/api/papers/${paperId}/summary`)
      .then((res) => {
        if (!res.ok) throw new Error("Failed to load paper summary.");
        return res.json();
      })
      .then((data) => {
        setSummaryData(data);
        setLoading(false);
      })
      .catch((err) => {
        setError(err.message);
        setLoading(false);
      });
  }, [paperId]);

  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  if (!paperId) return null;

  const s = summaryData?.summary;

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '920px' }}>
        <div className="modal-header">
          <div className="modal-title">
            <div className="modal-icon" style={{ background: 'var(--primary-soft)' }} aria-hidden="true">📖</div>
            <div style={{ minWidth: 0 }}>
              <h3>{summaryData?.title || 'Paper summary'}</h3>
              <div className="sub">✅ Built from the verified full text, with page references</div>
            </div>
          </div>

          <div className="btn-row" style={{ flexWrap: 'nowrap' }}>
            <button className="btn btn-secondary btn-sm" onClick={() => onOpenPdf(paperId, summaryData?.title)}>
              <FileText size={14} />
              <span>PDF</span>
            </button>
            <button className="icon-btn" onClick={onClose} aria-label="Close">
              <X size={18} />
            </button>
          </div>
        </div>

        <div className="modal-body">
          {loading && <LoadingBlock emoji="📖" title="Reading the paper" quips={QUIPS} />}

          {error && (
            <div className="alert alert-error">
              <span className="alert-emoji" aria-hidden="true">😵</span>
              <p>{error}</p>
            </div>
          )}

          {summaryData && s && (
            <>
              <div className="summary-grid">
                {TILES.map((t, i) => (
                  <div key={t.key} className={`summary-tile ${t.tint}`} style={{ animationDelay: `${i * 50}ms` }}>
                    <div className="summary-tile-head">
                      <h4><span aria-hidden="true">{t.emoji}</span> {t.title}</h4>
                      {t.validate && (
                        <button
                          className="btn btn-secondary btn-sm"
                          onClick={() => {
                            onClose();
                            onStartGapValidation(paperId, s[t.key]);
                          }}
                          title="Check whether later papers addressed this"
                        >
                          <Sparkles size={12} />
                          <span>Validate</span>
                        </button>
                      )}
                    </div>
                    <p>{s[t.key]}</p>
                  </div>
                ))}
              </div>

              {summaryData.evidence_references && summaryData.evidence_references.length > 0 && (
                <div className="evidence-refs">
                  <div className="block-label">📍 Where this came from</div>
                  <ul>
                    {summaryData.evidence_references.map((ev, idx) => (
                      <li key={idx}>
                        <span className="meta-pill">p. {ev.page_number} · {ev.section_name}</span>
                        <span style={{ fontStyle: 'italic' }}>“{ev.quote}”</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
