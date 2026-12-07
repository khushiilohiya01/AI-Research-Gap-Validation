import React, { useEffect, useMemo, useState } from 'react';

const CONFETTI_COLORS = ['#6c5ce7', '#8f80ff', '#c4bcff', '#4b3fc4'];

// One burst of falling confetti; re-mount with a new key to fire again.
export function Confetti({ pieces = 90 }) {
  const bits = useMemo(
    () =>
      Array.from({ length: pieces }, (_, i) => ({
        left: Math.random() * 100,
        dx: `${(Math.random() - 0.5) * 240}px`,
        rot: `${Math.random() * 900 - 450}deg`,
        dur: `${1.6 + Math.random() * 1.4}s`,
        delay: `${Math.random() * 0.35}s`,
        color: CONFETTI_COLORS[i % CONFETTI_COLORS.length],
        round: Math.random() > 0.6,
      })),
    [pieces]
  );

  return (
    <div className="confetti" aria-hidden="true">
      {bits.map((b, i) => (
        <i
          key={i}
          style={{
            left: `${b.left}%`,
            background: b.color,
            borderRadius: b.round ? '50%' : undefined,
            '--dx': b.dx,
            '--rot': b.rot,
            '--dur': b.dur,
            '--delay': b.delay,
          }}
        />
      ))}
    </div>
  );
}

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
