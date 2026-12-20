import { OUTCOMES, outcomeMeta } from '../../lib/outcomes';
import { outcomeCounts } from '../../lib/stats';
import type { RunSummary } from '../../schema/snapshot';

/** Outcome counts for two batches side by side: one pair of bars per outcome. */
export function OutcomeCompare({
  a,
  b,
  aRuns,
  bRuns,
}: {
  a: string;
  b: string;
  aRuns: readonly RunSummary[];
  bRuns: readonly RunSummary[];
}) {
  const ca = outcomeCounts(aRuns);
  const cb = outcomeCounts(bRuns);
  const peak = Math.max(1, ...OUTCOMES.flatMap((o) => [ca[o] ?? 0, cb[o] ?? 0]));
  return (
    <figure className="card flex flex-col p-5" aria-label="Outcome counts by batch">
      <figcaption className="mb-4 flex items-center justify-between text-sm font-medium">
        How runs ended
        <span className="flex gap-3 text-xs font-normal text-muted">
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="size-2 rounded-[3px] bg-cyan" />
            {a}
          </span>
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="size-2 rounded-[3px] bg-accent" />
            {b}
          </span>
        </span>
      </figcaption>
      <ul className="flex flex-col gap-3.5">
        {OUTCOMES.map((o) => {
          const meta = outcomeMeta(o);
          return (
            <li key={o} className="grid grid-cols-[110px_1fr] items-center gap-3">
              <span className="flex items-center gap-2 text-xs text-muted">
                <span
                  aria-hidden
                  className="size-2 rounded-[3px]"
                  style={{ background: meta.color }}
                />
                {meta.label}
              </span>
              <div className="flex flex-col gap-1">
                {(
                  [
                    [ca[o] ?? 0, 'var(--cyan)', a],
                    [cb[o] ?? 0, 'var(--accent)', b],
                  ] as const
                ).map(([n, color, name]) => (
                  <div
                    key={name}
                    className="flex items-center gap-2"
                    title={`${name}: ${String(n)}`}
                  >
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-3">
                      <div
                        className="h-full rounded-full"
                        style={{ width: `${String((n / peak) * 100)}%`, background: color }}
                      />
                    </div>
                    <span className="mono tnum w-6 text-right text-[11px] text-ink">{n}</span>
                  </div>
                ))}
              </div>
            </li>
          );
        })}
      </ul>
    </figure>
  );
}
