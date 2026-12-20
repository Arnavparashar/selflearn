import { Link } from 'react-router-dom';
import { humanize } from '../../lib/format';
import { latestRuns, passRate } from '../../lib/stats';
import type { Batch, Dataset, RunSummary } from '../../schema/snapshot';

/** Pass rate for each dataset (rows) in each batch (columns), as coloured cells. */
export function DatasetMatrix({
  datasets,
  batches,
  runs,
}: {
  datasets: readonly Dataset[];
  batches: readonly Batch[];
  runs: readonly RunSummary[];
}) {
  const latest = latestRuns(runs);
  return (
    <section aria-labelledby="matrix" className="card overflow-hidden">
      <div className="border-b border-line p-5">
        <h2 id="matrix" className="text-sm font-medium">
          Pass rate by dataset and batch
        </h2>
      </div>
      <div className="overflow-x-auto p-5">
        <table className="w-full min-w-[520px] border-separate border-spacing-1.5 text-left">
          <thead>
            <tr>
              <th
                scope="col"
                className="w-[38%] pb-1 text-[11px] font-medium tracking-wide text-muted uppercase"
              >
                Dataset
              </th>
              {batches.map((b) => (
                <th
                  key={b.name}
                  scope="col"
                  className="mono pb-1 text-center text-[11px] font-medium text-muted"
                >
                  {b.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {datasets.map((d) => (
              <tr key={d.id}>
                <th scope="row" className="pr-3 text-left font-normal">
                  <span className="block truncate text-[12.5px] text-ink">{humanize(d.id)}</span>
                  <span className="mono text-[11px] text-muted">{d.tactic_id}</span>
                </th>
                {batches.map((b) => {
                  const group = latest.filter((r) => r.batch === b.name && r.dataset === d.id);
                  if (group.length === 0) {
                    return (
                      <td
                        key={b.name}
                        className="rounded-lg bg-surface-2/50 py-2.5 text-center text-xs text-muted"
                      >
                        <span aria-label="no runs">·</span>
                      </td>
                    );
                  }
                  const rate = passRate(group);
                  const passed = group.filter((r) => r.passed).length;
                  return (
                    <td
                      key={b.name}
                      className="rounded-lg p-0 text-center"
                      style={{
                        background: `color-mix(in srgb, var(--passed) ${String(Math.round(rate * 62) + 6)}%, var(--surface-3))`,
                      }}
                    >
                      <Link
                        to={`/runs?batch=${b.name}&dataset=${d.id}`}
                        className="mono tnum block py-2.5 text-[12px] text-ink"
                        aria-label={`${humanize(d.id)}, ${b.name}: ${String(passed)} of ${String(group.length)} passed`}
                      >
                        {passed}/{group.length}
                      </Link>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
