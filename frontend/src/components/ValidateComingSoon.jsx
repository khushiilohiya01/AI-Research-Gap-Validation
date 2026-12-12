import React from 'react';

const STEPS = [
  'Pick a research gap (a limitation or future-work point) from a paper.',
  'Split the gap into clear conditions a later paper would have to meet.',
  'Search only papers published after it, reading just their method and results sections.',
  'Check the evidence with an NLI model and give a verdict — addressed, partially addressed, open or inconclusive — with the evidence pages.',
];

/** The Validate tab until gap validation is built in Part 2. */
export default function ValidateComingSoon() {
  return (
    <section className="card part2-card">
      <div className="empty-state">
        <span className="big-emoji" aria-hidden="true">🧪</span>
        <span className="chip">Coming in Part 2</span>
        <h3 className="section-title part2-title">Gap validation</h3>
        <p className="section-sub">Has a gap from a paper been closed by later research? Here is how Part 2 will check it:</p>
      </div>
      <ol className="part2-steps">
        {STEPS.map((step) => <li key={step}>{step}</li>)}
      </ol>
    </section>
  );
}
