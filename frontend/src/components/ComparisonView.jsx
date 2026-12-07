import React, { useState, useEffect } from 'react';
import { ArrowLeft, FileText } from 'lucide-react';
import { LoadingBlock } from './Fun';

const QUIPS = [
  'Lining the papers up shoulder to shoulder…',
  'Reading the methodology sections so you don\'t have to…',
  'Comparing datasets and benchmark numbers…',
  'Hunting for limitations hiding in the conclusions…',
  'Spotting the trade-offs…',
];

const SYNTHESIS = [
  { key: 'similarities', emoji: '🤝', title: 'What they share', tint: 'tint-neutral' },
  { key: 'differences', emoji: '🔀', title: 'Where they differ', tint: 'tint-neutral' },
  { key: 'trade_offs', emoji: '⚖️', title: 'Trade-offs', tint: 'tint-neutral' },
  { key: 'potential_gaps', emoji: '🕳️', title: 'Open research gaps', tint: 'tint-neutral' },
];

export default function ComparisonView({
  selectedPaperIds,
  onBack,
  onOpenPdf
}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!selectedPaperIds || selectedPaperIds.length < 2) return;
    setLoading(true);
    setError(null);

    fetch('/api/comparisons', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ paper_ids: selectedPaperIds })
    })
      .then((res) => {
        if (!res.ok) return res.json().then(e => { throw new Error(e.detail || "Comparison failed"); });
        return res.json();
      })
      .then((resData) => {
        setData(resData);
        setLoading(false);
      })
      .catch((err) => {
        setError(err.message);
        setLoading(false);
      });
  }, [selectedPaperIds]);

  return (
    <div>
      <div className="view-head">
        <button className="btn btn-secondary" onClick={onBack}>
          <ArrowLeft size={16} />
          <span>Back to results</span>
        </button>
        <h3 className="section-title">⚖️ Side-by-side · {selectedPaperIds.length} papers</h3>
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
          {data.comparability_notes && data.comparability_notes.length > 0 && (
            <div className="alert alert-warn">
              <span className="alert-emoji" aria-hidden="true">⚠️</span>
              <div>
                <div className="alert-title">Heads up: apples vs. oranges?</div>
                {data.comparability_notes.map((note, idx) => (
                  <p key={idx}>{note}</p>
                ))}
              </div>
            </div>
          )}

          <div className="compare-cols">
            {data.matrix.map((row, i) => (
              <div className="compare-col" key={row.paper_id} style={{ animationDelay: `${i * 80}ms` }}>
                <div className="compare-col-head">
                  <h4>{row.title}</h4>
                  <span className="year">{row.publication_year || 'Year N/A'}</span>
                  <button className="btn btn-secondary btn-sm" onClick={() => onOpenPdf(row.paper_id, row.title)}>
                    <FileText size={12} />
                    <span>PDF</span>
                  </button>
                </div>

                <div className="compare-field">
                  <div className="compare-label">🛠️ Methodology</div>
                  <p className="compare-val">{row.methodology}</p>
                  {row.dataset && <div className="compare-dataset">🗂️ {row.dataset}</div>}
                </div>
                <div className="compare-field">
                  <div className="compare-label">📈 Reported results</div>
                  <p className="compare-val">{row.reported_results}</p>
                </div>
                <div className="compare-field">
                  <div className="compare-label">🧱 Limitations</div>
                  <p className="compare-val">{row.limitations}</p>
                </div>
                <div className="compare-field">
                  <div className="compare-label">🔮 Future scope</div>
                  <p className="compare-val">{row.future_scope}</p>
                </div>
              </div>
            ))}
          </div>

          <div className="card synthesis">
            <div className="synthesis-head">
              <span style={{ fontSize: '1.6rem' }} aria-hidden="true">🧠</span>
              <h3>The big picture</h3>
            </div>

            <div className="synthesis-grid">
              {SYNTHESIS.map((s) => (
                <div key={s.key} className={`synth-box ${s.tint}`}>
                  <h4><span aria-hidden="true">{s.emoji}</span> {s.title}</h4>
                  <ul>
                    {(data.synthesis[s.key] || []).map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
