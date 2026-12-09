import React from 'react';
import { SlidersHorizontal, RotateCcw } from 'lucide-react';

export const EMPTY_FILTERS = {
  year_from: null,
  year_to: null,
  author: '',
  dataset: '',
  paper_type: '',
  sort: 'relevance',
};

const TYPE_LABELS = { experimental: 'Experimental', survey: 'Survey / review', dataset: 'Dataset paper' };

export function hasActiveFilters(f) {
  return Boolean(f.year_from || f.year_to || f.author.trim() || f.dataset || f.paper_type);
}

export default function SearchFilters({ filters, options, onChange, disabled }) {
  const years = (options?.years || []).map((y) => y.value);
  const set = (key, value) => onChange({ ...filters, [key]: value });
  const toYear = (v) => (v === '' ? null : Number(v));
  const active = hasActiveFilters(filters);

  return (
    <div className="filter-bar" role="group" aria-label="Search filters">
      <span className="filter-bar-label">
        <SlidersHorizontal size={14} aria-hidden="true" /> Filters
      </span>

      <label className="filter-field">
        <span>From</span>
        <select value={filters.year_from ?? ''} onChange={(e) => set('year_from', toYear(e.target.value))} disabled={disabled}>
          <option value="">Any year</option>
          {years.map((y) => (
            <option key={y} value={y} disabled={filters.year_to && y > filters.year_to}>{y}</option>
          ))}
        </select>
      </label>

      <label className="filter-field">
        <span>To</span>
        <select value={filters.year_to ?? ''} onChange={(e) => set('year_to', toYear(e.target.value))} disabled={disabled}>
          <option value="">Any year</option>
          {years.map((y) => (
            <option key={y} value={y} disabled={filters.year_from && y < filters.year_from}>{y}</option>
          ))}
        </select>
      </label>

      <label className="filter-field grow">
        <span>Author</span>
        <input
          type="text"
          value={filters.author}
          placeholder="Any author"
          onChange={(e) => set('author', e.target.value)}
          disabled={disabled}
        />
      </label>

      <label className="filter-field">
        <span>Dataset</span>
        <select value={filters.dataset} onChange={(e) => set('dataset', e.target.value)} disabled={disabled}>
          <option value="">Any dataset</option>
          {(options?.datasets || []).map((d) => (
            <option key={d.value} value={d.value}>{d.value} ({d.count})</option>
          ))}
        </select>
      </label>

      <label className="filter-field">
        <span>Type</span>
        <select value={filters.paper_type} onChange={(e) => set('paper_type', e.target.value)} disabled={disabled}>
          <option value="">Any type</option>
          {(options?.paper_types || []).map((t) => (
            <option key={t.value} value={t.value}>{TYPE_LABELS[t.value] || t.value} ({t.count})</option>
          ))}
        </select>
      </label>

      <label className="filter-field">
        <span>Sort</span>
        <select value={filters.sort} onChange={(e) => set('sort', e.target.value)} disabled={disabled}>
          <option value="relevance">Relevance</option>
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
        </select>
      </label>

      {active && (
        <button
          type="button"
          className="btn btn-ghost btn-sm filter-reset"
          onClick={() => onChange({ ...EMPTY_FILTERS, sort: filters.sort })}
          disabled={disabled}
        >
          <RotateCcw size={13} />
          <span>Clear</span>
        </button>
      )}
    </div>
  );
}
