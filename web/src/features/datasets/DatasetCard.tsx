import { Link } from 'react-router-dom';
import { Chip } from '../../components/Pills';
import { formatDuration, formatInt, humanize, spanSeconds } from '../../lib/format';
import { SPLITS } from '../../lib/stats';
import type { Dataset, Split, Task } from '../../schema/snapshot';

interface Props {
  dataset: Dataset;
  tasks: readonly Task[];
  maxSpanSeconds: number;
  passed: number;
  total: number;
  batchName: string;
}

/** One dataset: tactic, time span, rows per table and tasks per split. Click to see its runs. */
export function DatasetCard({ dataset, tasks, maxSpanSeconds, passed, total, batchName }: Props) {
  const span = spanSeconds(dataset.span_start, dataset.span_end);
  const heldOut = tasks.length > 0 && tasks.every((t) => t.split === 'test');
  const typed = Object.entries(dataset.tables).filter(([name]) => name !== 'raw_events');
  const peak = Math.max(1, ...typed.map(([, n]) => n));
  const rawTotal = dataset.tables['raw_events'] ?? 0;
  const perSplit = (s: Split) => tasks.filter((t) => t.split === s).length;

  return (
    <Link
      to={`/runs?dataset=${dataset.id}&batch=all`}
      className="card group flex flex-col gap-5 p-5 transition-colors duration-150 hover:border-line-strong"
    >
      <header className="flex flex-col gap-2">
        <div className="flex flex-wrap gap-1.5">
          <Chip tone="accent" mono>
            {dataset.tactic_id}
          </Chip>
          <Chip>{dataset.tactic_name}</Chip>
        </div>
        <div className="flex items-start justify-between gap-3">
          <h2 className="text-[15px] leading-snug font-semibold tracking-tight capitalize">
            {humanize(dataset.id)}
          </h2>
          {heldOut ? (
            <Chip tone="orange" title="Every task of this dataset is in the test split">
              Held out
            </Chip>
          ) : null}
        </div>
      </header>

      <div>
        <div className="mb-1.5 flex items-baseline justify-between text-xs">
          <span className="text-muted">Time span in the logs</span>
          <span className="mono tnum text-ink">{formatDuration(span)}</span>
        </div>
        <div className="h-1.5 overflow-hidden rounded-full bg-surface-3" aria-hidden>
          <div
            className="h-full rounded-full"
            style={{
              width: `${String(Math.max(6, (span / Math.max(1, maxSpanSeconds)) * 100))}%`,
              background: 'linear-gradient(90deg, var(--accent), var(--cyan))',
            }}
          />
        </div>
      </div>

      <div>
        <div className="mb-2 flex items-baseline justify-between text-xs">
          <span className="text-muted">Rows per table</span>
          <span className="mono tnum text-muted">{formatInt(rawTotal)} events</span>
        </div>
        <ul className="flex flex-col gap-1.5">
          {typed.map(([name, count]) => (
            <li
              key={name}
              className="grid grid-cols-[1fr_72px_44px] items-center gap-2 text-[11.5px]"
            >
              <span className="mono truncate text-muted">{name}</span>
              <span className="h-1.5 overflow-hidden rounded-full bg-surface-3" aria-hidden>
                <span
                  className="block h-full rounded-full bg-cyan/80"
                  style={{ width: `${String(Math.max(count > 0 ? 4 : 0, (count / peak) * 100))}%` }}
                />
              </span>
              <span className="mono tnum text-right text-ink">{formatInt(count)}</span>
            </li>
          ))}
        </ul>
      </div>

      <footer className="mt-auto flex items-end justify-between gap-3 border-t border-line pt-4">
        <dl className="flex gap-5">
          {SPLITS.map((s) => (
            <div key={s}>
              <dt className="text-[11px] text-muted">{s}</dt>
              <dd className="mono tnum text-[13px] text-ink">
                {perSplit(s)} {perSplit(s) === 1 ? 'task' : 'tasks'}
              </dd>
            </div>
          ))}
        </dl>
        <span className="mono tnum text-xs text-muted" title={`In ${batchName}`}>
          {passed}/{total} passed
        </span>
      </footer>
    </Link>
  );
}
