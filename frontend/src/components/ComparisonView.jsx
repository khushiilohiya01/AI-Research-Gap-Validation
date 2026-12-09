import React, { useState, useEffect } from 'react';
import { ArrowLeft, FileText } from 'lucide-react';
import { LoadingBlock } from './Fun';

const QUIPS = [
  'Lining the papers up shoulder to shoulder…',
  'Reading the methodology sections so you don\'t have to…',
  'Checking which datasets they share…',
  'Hunting for limitations hiding in the conclusions…',
];

const FIELDS = [
  { key: 'methodology', emoji: '🛠️', title: 'Methodology' },
  { key: 'datasets', emoji: '🗂️', title: 'Datasets' },
  { key: 'key_figures', emoji: '📈', title: 'Key figures' },
  { key: 'limitations', emoji: '🧱', title: 'Limitations' },
  { key: 'future_work', emoji: '🔮', title: 'Future work' },
];

const GROUP_EMOJI = { datasets: '🗂️', methods: '🛠️', results: '📊', limitations_future: '🧭' };
const TYPE_LABELS = { experimental: 'Experimental', survey: 'Survey', dataset: 'Dataset paper' };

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
  return groups.map((g) => `p. ${g.from === g.to ? g.from : `${g.from}–${g.to}`} · ${g.section}`).join('; ');
}

/** A field's whole-sentence preview, with "Show more" for the full text. */
function CompareField({ field, emoji, title }) {
  const [open, setOpen] = useState(false);
  const missing = field.status !== 'reported';
  const long = field.preview !== field.text;
  return (
    <div className={`compare-field${missing ? ' is-missing' : ''}`}>
      <div className="compare-label">
        <span>{emoji} {title}</span>
        {field.needs_review && (
          <span className="check-flag" title={field.review_reason || 'Extraction is uncertain; check against the paper.'}>check</span>
        )}
      </div>
      <p className="compare-val">{open || !long ? field.text : field.preview}</p>
      {long && (
        <button className="summary-more" onClick={() => setOpen(!open)}>{open ? 'Show less' : 'Show more'}</button>
      )}
      {field.page_refs.length > 0 && <div className="page-ref">📍 {formatRefs(field.page_refs)}</div>}
    </div>
  );
}

function errorText(detail) {
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join(' ');
  return detail || 'Comparison failed';
}

export default function ComparisonView({ selectedPaperIds, compareLimits, onBack, onOpenPdf }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const { min_papers: minPapers = 2, max_papers: maxPapers = 4 } = compareLimits || {};

  useEffect(() => {
    if (!selectedPaperIds || selectedPaperIds.length < minPapers || selectedPaperIds.length > maxPapers) {
      setLoading(false);
      setError(`Pick ${minPapers}–${maxPapers} papers to compare.`);
      return;
    }
    setLoading(true);
    setError(null);
    fetch('/api/comparisons', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ paper_ids: selectedPaperIds })
    })
      .then((res) => {
        if (!res.ok) return res.json().then((e) => { throw new Error(errorText(e.detail)); });
        return res.json();
      })
      .then((resData) => { setData(resData); setLoading(false); })
      .catch((err) => { setError(err.message); setLoading(false); });
  }, [selectedPaperIds, minPapers, maxPapers]);

  const names = data ? Object.fromEntries(data.matrix.map((c) => [c.paper_id, c.short_name])) : {};

  return (
    <div>
      <div className="view-head">
        <button className="btn btn-secondary" onClick={onBack}>
          <ArrowLeft size={16} />
          <span>Back to results</span>
        </button>
        <h3 className="section-title">⚖️ Side-by-side · {selectedPaperIds.length} papers</h3>
        {data && data.corpus_version && <span className="corpus-tag">corpus v{data.corpus_version}</span>}
      </div>

      {loading && <LoadingBlock emoji="⚖️" title="Weighing the papers" quips={QUIPS} />}

      {error && (
        <div className="alert alert-error">
          <span className="alert-emoji" aria-hidden="true">😵</span>
          <div>
            <div className="alert-title">The comparison tripped up</div>
            <p>{error}</p>
          </div>
        </div>
      )}

      {data && !loading && (
        <div>
          <div className={`alert ${data.compatibility.comparable ? 'alert-info' : 'alert-warn'}`}>
            <span className="alert-emoji" aria-hidden="true">{data.compatibility.comparable ? '🔗' : '⚠️'}</span>
            <div>
              <div className="alert-title">
                {data.compatibility.comparable ? 'Some numbers can be compared' : "These numbers can't be compared directly"}
              </div>
              {data.compatibility.notes.map((note, idx) => <p key={idx}>{note}</p>)}
            </div>
          </div>

          <div className="compare-cols">
            {data.matrix.map((col, i) => (
              <div className="compare-col" key={col.paper_id} style={{ animationDelay: `${i * 80}ms` }}>
                <div className="compare-col-head">
                  <h4>{col.title}</h4>
                  <div className="compare-meta">
                    <span className="compare-name">{col.short_name}</span>
                    <span className={`type-tag${col.is_survey ? ' is-survey' : ''}`}>{TYPE_LABELS[col.paper_type] || col.paper_type || 'Type N/A'}</span>
                  </div>
                  <div className="compare-venue">{col.publication_year || 'Year N/A'} · {col.venue || 'Venue N/A'}</div>
                  <button className="btn btn-secondary btn-sm" onClick={() => onOpenPdf(col.paper_id, col.title)}>
                    <FileText size={12} />
                    <span>PDF</span>
                  </button>
                </div>
                {FIELDS.map((f) => <CompareField key={f.key} field={col[f.key]} emoji={f.emoji} title={f.title} />)}
              </div>
            ))}
          </div>

          {data.results_side_by_side.length > 0 && (
            <div className="card shared-results">
              <h3>📊 Results on shared datasets</h3>
              {data.results_side_by_side.map((block) => (
                <table className="shared-results-table" key={block.dataset}>
                  <caption>{block.dataset}</caption>
                  <tbody>
                    {block.rows.map((r) => (
                      <tr key={r.paper_id}>
                        <th scope="row">{names[r.paper_id]}</th>
                        <td>
                          {r.figures}
                          {!r.figures_on_dataset && <span className="muted"> (the paper does not tie these figures to {block.dataset})</span>}
                        </td>
                        <td className="page-ref">{r.page_refs.length > 0 ? `📍 ${formatRefs(r.page_refs)}` : ''}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ))}
            </div>
          )}

          <div className="card synthesis">
            <div className="synthesis-head">
              <span style={{ fontSize: '1.6rem' }} aria-hidden="true">🧠</span>
              <h3>What these papers show together</h3>
            </div>
            <div className="synthesis-grid">
              {data.findings.map((group) => (
                <div key={group.key} className="synth-box tint-neutral">
                  <h4><span aria-hidden="true">{GROUP_EMOJI[group.key]}</span> {group.title}</h4>
                  {group.findings.length > 0 ? (
                    <ul>
                      {group.findings.map((f, idx) => (
                        <li key={idx}>
                          {f.text}
                          <span className="finding-papers">
                            {f.paper_ids.map((pid) => <span className="paper-chip" key={pid}>{names[pid]}</span>)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="empty-note">{group.empty_note}</p>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
