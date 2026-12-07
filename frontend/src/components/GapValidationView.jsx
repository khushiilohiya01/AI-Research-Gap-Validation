import React, { useState, useEffect } from 'react';
import { Loader2, FileText, Sparkles } from 'lucide-react';
import StatusBadge, { getVerdict } from './StatusBadge';
import { LoadingBlock } from './Fun';

const QUIPS = [
  'Travelling forward in time through the literature…',
  'Only looking at papers published after the source…',
  'Reading evidence passages page by page…',
  'Weighing what was solved against what wasn\'t…',
  'Double-checking every citation is real…',
];

const GAP_IDEAS = [
  'High computational overhead of CNN-LSTM models on edge devices',
  'High false positive rate when detecting zero-day attacks',
  'Models evaluated only on outdated datasets like KDD99',
];

export default function GapValidationView({
  initialSourcePaperId,
  initialGapStatement,
  allPapers,
  onOpenPdf,
  onCelebrate
}) {
  const [sourcePaperId, setSourcePaperId] = useState(initialSourcePaperId || (allPapers[0]?.paper_id || ""));
  const [gapStatement, setGapStatement] = useState(
    initialGapStatement || "High computational complexity and inference latency when classifying zero-day volumetric DDoS attacks under high wire speeds."
  );
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (initialSourcePaperId) setSourcePaperId(initialSourcePaperId);
    if (initialGapStatement) setGapStatement(initialGapStatement);
  }, [initialSourcePaperId, initialGapStatement]);

  useEffect(() => {
    if (!sourcePaperId && allPapers[0]) setSourcePaperId(allPapers[0].paper_id);
  }, [allPapers, sourcePaperId]);

  const handleValidate = (e) => {
    e.preventDefault();
    if (!sourcePaperId || !gapStatement.trim()) return;

    setLoading(true);
    setError(null);
    setResult(null);

    fetch('/api/gap-validations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        source_paper_id: sourcePaperId,
        gap_statement: gapStatement.trim()
      })
    })
      .then((res) => {
        if (!res.ok) return res.json().then(e => { throw new Error(e.detail || "Validation failed"); });
        return res.json();
      })
      .then((resData) => {
        setResult(resData);
        setLoading(false);
        onCelebrate?.();
      })
      .catch((err) => {
        setError(err.message);
        setLoading(false);
      });
  };

  const verdict = result ? getVerdict(result.overall_status) : null;

  return (
    <div className="gap-layout">
      <div className="card form-card">
        <div className="form-head">
          <div className="form-head-emoji" aria-hidden="true">🧪</div>
          <div>
            <h3>Has this gap been closed yet?</h3>
            <div className="section-sub">
              We scan papers published <em>after</em> your source paper and check whether any of them solved its limitation.
            </div>
          </div>
        </div>

        <form onSubmit={handleValidate}>
          <div className="form-group">
            <label className="form-label" htmlFor="gap-source"><span className="step">1</span> Which paper raised the gap?</label>
            <select
              id="gap-source"
              className="form-select"
              value={sourcePaperId}
              onChange={(e) => setSourcePaperId(e.target.value)}
            >
              {allPapers.map((p) => (
                <option key={p.paper_id} value={p.paper_id}>
                  {p.title} ({p.publication_year || 'Year N/A'})
                </option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="gap-statement"><span className="step">2</span> What's the limitation or future-work idea?</label>
            <textarea
              id="gap-statement"
              className="form-textarea"
              rows={3}
              value={gapStatement}
              onChange={(e) => setGapStatement(e.target.value)}
              placeholder="Describe the limitation in a sentence or two…"
            />
            <div className="idea-chips">
              <span className="try-label">Need an idea?</span>
              {GAP_IDEAS.map((idea) => (
                <button type="button" key={idea} className="try-chip" onClick={() => setGapStatement(idea)}>
                  {idea.length > 42 ? idea.slice(0, 42) + '…' : idea}
                </button>
              ))}
            </div>
          </div>

          <button
            type="submit"
            className="btn btn-primary btn-lg"
            disabled={loading || !sourcePaperId || !gapStatement.trim()}
          >
            {loading ? (
              <>
                <Loader2 size={18} className="animate-spin" />
                <span>Investigating…</span>
              </>
            ) : (
              <>
                <Sparkles size={18} />
                <span>Check the literature</span>
              </>
            )}
          </button>
        </form>
      </div>

      {loading && (
        <div className="card">
          <LoadingBlock emoji="🕰️" title="Time-travelling through later papers" quips={QUIPS} />
        </div>
      )}

      {error && (
        <div className="alert alert-error">
          <span className="alert-emoji" aria-hidden="true">😵</span>
          <div>
            <div className="alert-title">Validation hit a snag</div>
            <p>{error}</p>
          </div>
        </div>
      )}

      {result && (
        <div className="card verdict">
          <div className={`verdict-hero v-${verdict.key}`}>
            <span className="verdict-emoji" aria-hidden="true">{verdict.emoji}</span>
            <div>
              <div className="label">The verdict</div>
              <h3>{verdict.label}</h3>
              <div>{verdict.blurb}</div>
              <div className="src">
                Source: <strong>{result.source_paper_title}</strong> · baseline year {result.source_paper_year || 'N/A'}
              </div>
            </div>
          </div>

          <div className="block-label">The gap you asked about</div>
          <blockquote className="quote">{result.original_gap_statement}</blockquote>

          <div className="block-label">Why we think so</div>
          <p className="rationale">{result.rationale}</p>

          <div className="block-label" style={{ marginBottom: '0.9rem' }}>
            🗓️ Later papers we checked ({result.candidate_follow_up_papers.length})
          </div>

          {result.candidate_follow_up_papers.length === 0 ? (
            <div className="alert alert-info">
              <span className="alert-emoji" aria-hidden="true">🏜️</span>
              <p>No later papers in the dataset touched on this gap.</p>
            </div>
          ) : (
            <div className="timeline">
              {result.candidate_follow_up_papers.map((cand, i) => (
                <div key={cand.paper_id} className="evidence" style={{ animationDelay: `${i * 70}ms` }}>
                  <div className="evidence-top">
                    <div className="evidence-title">
                      <span className="yr">{cand.publication_year || 'N/A'}</span>
                      {cand.title}
                    </div>
                    <div className="btn-row" style={{ alignItems: 'center' }}>
                      <StatusBadge status={cand.outcome_status} />
                      <button className="btn btn-secondary btn-sm" onClick={() => onOpenPdf(cand.paper_id, cand.title)}>
                        <FileText size={12} />
                        <span>PDF</span>
                      </button>
                    </div>
                  </div>

                  <div className="evidence-passage">
                    <span className="where">p. {cand.evidence_page} · {cand.evidence_section}</span>
                    “{cand.evidence_quote}”
                  </div>

                  <div className="evidence-findings">
                    <span className="for">Findings: </span>{cand.evidence_for}
                    {cand.evidence_against && <span className="against"> ({cand.evidence_against})</span>}
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="disclaimer">
            <span aria-hidden="true">📌</span>
            <span><strong>Scope note: </strong>{result.corpus_scope_disclaimer}</span>
          </div>
        </div>
      )}
    </div>
  );
}
