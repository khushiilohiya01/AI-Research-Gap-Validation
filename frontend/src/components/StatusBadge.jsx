import React from 'react';

// Maps every status string the backend may return (gap validation + chat
// classification) onto one of four friendly verdicts.
export function getVerdict(status) {
  switch (status) {
    case 'Overcome':
    case 'Addressed':
      return { key: 'ok', cls: 'addressed', emoji: '✅', label: 'Overcome', blurb: 'Later papers have solved this one!' };
    case 'Partially Overcome':
    case 'Partially addressed':
      return { key: 'warn', cls: 'partially-addressed', emoji: '🌗', label: 'Partially Overcome', blurb: 'Some progress, but not fully cracked yet.' };
    case 'Not Demonstrated as Overcome in the Available Dataset':
    case 'Not demonstrated in the available papers':
      return { key: 'bad', cls: 'not-demonstrated', emoji: '🚧', label: 'Not Demonstrated as Overcome', blurb: 'Still an open gap in this dataset — research opportunity!' };
    default:
      return { key: 'meh', cls: 'insufficient', emoji: '🤔', label: 'Insufficient Evidence', blurb: 'Not enough evidence to call it either way.' };
  }
}

export default function StatusBadge({ status }) {
  const v = getVerdict(status);
  return (
    <span className={`status-badge ${v.cls}`}>
      <span aria-hidden="true">{v.emoji}</span>
      <span>{v.label}</span>
    </span>
  );
}
