import { StackedBar } from '../../components/StackedBar';
import { formatPct } from '../../lib/format';
import { OUTCOMES, outcomeMeta } from '../../lib/outcomes';
import { outcomeCounts, passRate, SPLITS } from '../../lib/stats';
import type { RunSummary } from '../../schema/snapshot';

/** How runs ended, as one stacked bar per split, with a legend. */
export function OutcomeBreakdown({ runs }: { runs: readonly RunSummary[] }) {
  const total = outcomeCounts(runs);
  return (
    <section aria-labelledby="outcomes" className="card flex flex-col gap-5 p-5">
      <h2 id="outcomes" className="text-sm font-medium">
        How runs ended
      </h2>
      <div className="flex flex-col gap-4">
        {SPLITS.map((split) => {
          const group = runs.filter((r) => r.split === split);
          return (
            <div key={split}>
              <div className="mb-1.5 flex items-baseline justify-between text-xs">
                <span className="capitalize text-ink">{split}</span>
                <span className="mono tnum text-muted">
                  {group.filter((r) => r.passed).length}/{group.length} passed ·{' '}
                  {formatPct(passRate(group), 0)}
                </span>
              </div>
              <StackedBar counts={outcomeCounts(group)} label={`${split} split`} height={12} />
            </div>
          );
        })}
      </div>
      <ul className="grid grid-cols-2 gap-x-4 gap-y-2 border-t border-line pt-4 text-xs">
        {OUTCOMES.map((o) => (
          <li key={o} className="flex items-center gap-2 text-muted">
            <span
              aria-hidden
              className="size-2 rounded-[3px]"
              style={{ background: outcomeMeta(o).color }}
            />
            <span className="flex-1">{outcomeMeta(o).label}</span>
            <span className="mono tnum text-ink">{total[o] ?? 0}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
