import { ArrowRight } from 'lucide-react';
import { useId } from 'react';
import { formatPct } from '../../lib/format';
import type { Batch } from '../../schema/snapshot';

function Pick({
  label,
  value,
  batches,
  onChange,
  color,
}: {
  label: string;
  value: string;
  batches: readonly Batch[];
  onChange: (name: string) => void;
  color: string;
}) {
  const id = useId();
  const batch = batches.find((b) => b.name === value);
  return (
    <div className="flex min-w-[220px] flex-1 flex-col gap-1.5">
      <label htmlFor={id} className="eyebrow flex items-center gap-2">
        <span aria-hidden className="size-2 rounded-[3px]" style={{ background: color }} />
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
        }}
        className="mono h-10 cursor-pointer rounded-xl border border-line bg-raised px-3 text-[13px] text-ink hover:border-line-strong"
      >
        {batches.map((b) => (
          <option key={b.name} value={b.name}>
            {b.name}
          </option>
        ))}
      </select>
      {batch ? (
        <span className="mono tnum text-xs text-muted">
          {formatPct(batch.pass_rate)} · {batch.passed}/{batch.tasks_finished} passed
        </span>
      ) : null}
    </div>
  );
}

/** Two selects: the batch to start from and the batch to compare it with. */
export function BatchPicker({
  batches,
  a,
  b,
  onChange,
}: {
  batches: readonly Batch[];
  a: string;
  b: string;
  onChange: (key: 'a' | 'b', name: string) => void;
}) {
  return (
    <div className="card flex flex-wrap items-center gap-4 p-5">
      <Pick
        label="Compare"
        value={a}
        batches={batches}
        color="var(--cyan)"
        onChange={(n) => {
          onChange('a', n);
        }}
      />
      <ArrowRight size={18} className="hidden shrink-0 text-muted sm:block" aria-hidden />
      <Pick
        label="With"
        value={b}
        batches={batches}
        color="var(--accent)"
        onChange={(n) => {
          onChange('b', n);
        }}
      />
    </div>
  );
}
