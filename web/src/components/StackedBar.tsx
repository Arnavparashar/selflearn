import { OUTCOMES, outcomeMeta } from '../lib/outcomes';

/** A horizontal bar split by outcome. Segments are sized by count. */
export function StackedBar({
  counts,
  height = 10,
  label,
}: {
  counts: Record<string, number>;
  height?: number;
  label: string;
}) {
  const total = OUTCOMES.reduce((sum, o) => sum + (counts[o] ?? 0), 0);
  const summary = OUTCOMES.filter((o) => (counts[o] ?? 0) > 0)
    .map((o) => `${outcomeMeta(o).label} ${String(counts[o])}`)
    .join(', ');
  return (
    <div
      role="img"
      aria-label={`${label}: ${summary || 'no runs'}`}
      className="flex w-full gap-[2px] overflow-hidden rounded-full bg-surface-3"
      style={{ height }}
    >
      {total === 0
        ? null
        : OUTCOMES.map((o) => {
            const n = counts[o] ?? 0;
            if (n === 0) return null;
            return (
              <div
                key={o}
                title={`${outcomeMeta(o).label}: ${String(n)}`}
                style={{ width: `${String((n / total) * 100)}%`, background: outcomeMeta(o).color }}
              />
            );
          })}
    </div>
  );
}
