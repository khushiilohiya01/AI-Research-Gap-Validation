import React, { useEffect, useState } from 'react';
import { X, FileText, Sparkles, MessageCircle } from 'lucide-react';
import { LoadingBlock } from './Fun';

const QUIPS = [
  'Skimming the abstract…',
  'Pulling out the methodology…',
  'Finding the numbers that matter…',
  'Tagging each claim with its page…',
];

const TILES = {
  research_problem: { emoji: '❓', title: 'The problem' },
  contribution: { emoji: '💡', title: 'Contribution' },
  methodology: { emoji: '🛠️', title: 'How they did it' },
  datasets: { emoji: '🗂️', title: 'Datasets' },
  experimental_setup: { emoji: '🔬', title: 'Experimental setup' },
  results: { emoji: '📈', title: 'Results' },
  limitations: { emoji: '🧱', title: 'Limitations', validate: true },
  future_work: { emoji: '🔮', title: 'Future work', validate: true },
};

const LONG_FIELD = 600; // characters shown before "Show more"

/** "p. 4–6 · Methodology; p. 1 · Abstract": consecutive pages of one section are merged. */
function formatRefs(refs) {
  const groups = [];
  refs.forEach(({ page_number: page, section_name: section }) => {
    const last = groups[groups.length - 1];
    if (last && last.section === section && page <= last.to + 1 && page >= last.from) {
      last.to = Math.max(last.to, page);
    } else {
      groups.push({ section, from: page, to: page });
    }
  });
  return groups
    .map((g) => `p. ${g.from === g.to ? g.from : `${g.from}–${g.to}`} · ${g.section}`)
    .join('; ');
}

function FieldText({ text }) {
  const [open, setOpen] = useState(false);
  if (text.length <= LONG_FIELD) return <p>{text}</p>;
  const cut = text.slice(0, LONG_FIELD);
  return (
    <>
      <p>{open ? text : `${cut.slice(0, cut.lastIndexOf(' '))}…`}</p>
      <button className="summary-more" onClick={() => setOpen(!open)}>
        {open ? 'Show less' : 'Show more'}
      </button>
    </>
  );
}

export default function PaperSummaryModal({ paperId, onClose, onOpenPdf, onStartGapValidation, onOpenChat }) {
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
            {onOpenChat && (
              <button className="btn btn-primary btn-sm" onClick={() => onOpenChat(paperId, summaryData?.title)}>
                <MessageCircle size={14} />
                <span>Chat with this paper</span>
              </button>
            )}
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
                {(summaryData.fields || []).map((f, i) => {
                  const t = TILES[f.key] || { emoji: '•', title: f.label };
                  const reported = f.status === 'reported';
                  return (
                    <div key={f.key} className={`summary-tile tint-neutral${reported ? '' : ' is-missing'}`} style={{ animationDelay: `${i * 50}ms` }}>
                      <div className="summary-tile-head">
                        <h4>
                          <span aria-hidden="true">{t.emoji}</span> {t.title}
                          {f.needs_review && (
                            <span className="check-flag" title={f.review_reason || 'Extraction is uncertain; check against the paper.'}>
                              check
                            </span>
                          )}
                        </h4>
                        {t.validate && reported && (
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => {
                              onClose();
                              onStartGapValidation(paperId, f.text);
                            }}
                            title="Check whether later papers addressed this"
                          >
                            <Sparkles size={12} />
                            <span>Validate</span>
                          </button>
                        )}
                      </div>
                      <FieldText text={f.text} />
                      {f.page_refs.length > 0 && (
                        <div className="page-ref">📍 {formatRefs(f.page_refs)}</div>
                      )}
                      {f.needs_review && f.review_reason && <div className="review-reason">{f.review_reason}</div>}
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
