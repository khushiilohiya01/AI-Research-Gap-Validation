import React from 'react';
import { ArrowRight, X } from 'lucide-react';

export default function AmbiguityModal({ candidates, onSelectCandidate, onCancel }) {
  if (!candidates || candidates.length === 0) return null;

  return (
    <div className="ambiguity">
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem', alignItems: 'flex-start' }}>
        <div>
          <h3>🧐 Which one did you mean?</h3>
          <p>A few papers look a lot like your title. Pick the one you want to start from:</p>
        </div>
        <button className="btn btn-ghost btn-sm" onClick={onCancel} aria-label="Dismiss">
          <X size={16} />
        </button>
      </div>

      <div className="candidate-list">
        {candidates.map((cand) => (
          <div key={cand.paper_id} className="candidate">
            <div>
              <div className="candidate-title">{cand.title}</div>
              <div className="candidate-meta">
                <span>📅 <strong>{cand.publication_year || 'N/A'}</strong></span>
                <span>🎯 <strong>{Math.round(cand.similarity_score * 100)}%</strong> match</span>
              </div>
            </div>

            <button className="btn btn-primary btn-sm" onClick={() => onSelectCandidate(cand)}>
              <span>This one</span>
              <ArrowRight size={14} />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
