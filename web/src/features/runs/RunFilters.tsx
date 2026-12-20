import { Search, X } from 'lucide-react';
import type { RunFilters } from '../../lib/stats';

interface Option {
  value: string;
  label: string;
}

function Select({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Option[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex min-w-0 flex-col gap-1">
      <span className="eyebrow !text-[10px]">{label}</span>
      <select
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
        }}
        className="h-8 cursor-pointer rounded-lg border border-line bg-raised px-2 text-[12.5px] text-ink hover:border-line-strong"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

const ANY = { value: '', label: 'Any' };

interface Props {
  filters: RunFilters;
  batches: string[];
  datasets: string[];
  tactics: string[];
  outcomes: Option[];
  shown: number;
  total: number;
  isDefault: boolean;
  onChange: (key: keyof RunFilters, value: string) => void;
  onClear: () => void;
}

/** The filter bar above the runs table. Every control writes to the URL query string. */
export function RunFilterBar({
  filters,
  batches,
  datasets,
  tactics,
  outcomes,
  shown,
  total,
  isDefault,
  onChange,
  onClear,
}: Props) {
  return (
    <div className="flex flex-wrap items-end gap-x-4 gap-y-3 border-b border-line p-4">
      <label className="flex min-w-[170px] flex-1 flex-col gap-1">
        <span className="eyebrow !text-[10px]">Search</span>
        <span className="relative block">
          <Search
            size={13}
            className="pointer-events-none absolute top-2.5 left-2.5 text-muted"
            aria-hidden
          />
          <input
            type="search"
            value={filters.q}
            onChange={(e) => {
              onChange('q', e.target.value);
            }}
            placeholder="Task or run id"
            className="h-8 w-full rounded-lg border border-line bg-raised pr-2 pl-8 text-[12.5px] text-ink placeholder:text-muted hover:border-line-strong"
          />
        </span>
      </label>
      <Select
        label="Batch"
        value={filters.batch}
        options={[
          { value: 'all', label: 'All batches' },
          ...batches.map((b) => ({ value: b, label: b })),
        ]}
        onChange={(v) => {
          onChange('batch', v);
        }}
      />
      <Select
        label="Split"
        value={filters.split}
        options={[ANY, ...['learning', 'regression', 'test'].map((s) => ({ value: s, label: s }))]}
        onChange={(v) => {
          onChange('split', v);
        }}
      />
      <Select
        label="Tier"
        value={filters.tier}
        options={[ANY, ...['easy', 'medium', 'hard'].map((s) => ({ value: s, label: s }))]}
        onChange={(v) => {
          onChange('tier', v);
        }}
      />
      <Select
        label="Dataset"
        value={filters.dataset}
        options={[ANY, ...datasets.map((d) => ({ value: d, label: d }))]}
        onChange={(v) => {
          onChange('dataset', v);
        }}
      />
      <Select
        label="Tactic"
        value={filters.tactic}
        options={[ANY, ...tactics.map((t) => ({ value: t, label: t }))]}
        onChange={(v) => {
          onChange('tactic', v);
        }}
      />
      <Select
        label="Outcome"
        value={filters.outcome}
        options={[ANY, ...outcomes]}
        onChange={(v) => {
          onChange('outcome', v);
        }}
      />
      <div className="ml-auto flex items-center gap-3 pb-1">
        <span className="mono tnum text-xs text-muted" aria-live="polite">
          {shown} of {total} runs
        </span>
        {isDefault ? null : (
          <button
            type="button"
            onClick={onClear}
            className="flex items-center gap-1 rounded-lg border border-line px-2 py-1 text-xs text-muted transition-colors duration-150 hover:border-line-strong hover:text-ink"
          >
            <X size={12} aria-hidden />
            Clear
          </button>
        )}
      </div>
    </div>
  );
}
