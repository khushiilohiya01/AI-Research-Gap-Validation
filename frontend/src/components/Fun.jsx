import React, { useEffect, useState } from 'react';

export function Toast({ toast }) {
  if (!toast) return null;
  return (
    <div className="toast" role="status" key={toast.id}>
      <span>{toast.emoji}</span>
      <span>{toast.text}</span>
    </div>
  );
}

// Cycles through playful status lines while something slow is running.
export function useQuip(quips, active, intervalMs = 2200) {
  const [idx, setIdx] = useState(0);
  useEffect(() => {
    if (!active) return;
    setIdx(0);
    const t = setInterval(() => setIdx((i) => (i + 1) % quips.length), intervalMs);
    return () => clearInterval(t);
  }, [active, quips, intervalMs]);
  return quips[idx];
}

export function LoadingBlock({ emoji, title, quips }) {
  const quip = useQuip(quips, true);
  return (
    <div className="loading-block">
      <div className="loader-orb">{emoji}</div>
      <h3>{title}</h3>
      <p className="quip" key={quip}>{quip}</p>
    </div>
  );
}

export function Typing() {
  return (
    <span className="typing" aria-label="Thinking">
      <i /><i /><i />
    </span>
  );
}
