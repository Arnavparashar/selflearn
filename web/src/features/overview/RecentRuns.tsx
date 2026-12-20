import { ArrowUpRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { OutcomePill, ScoreBar } from '../../components/Pills';
import { formatMs, shortRunId } from '../../lib/format';
import type { RunSummary, Task } from '../../schema/snapshot';

/** The newest runs of the active batch, newest first. */
export function RecentRuns({
  runs,
  tasksById,
  batchName,
}: {
  runs: readonly RunSummary[];
  tasksById: ReadonlyMap<string, Task>;
  batchName: string;
}) {
  return (
    <section aria-labelledby="recent-runs" className="card flex flex-col p-5">
      <div className="mb-3 flex items-center justify-between">
        <h2 id="recent-runs" className="text-sm font-medium">
          Recent runs
        </h2>
        <Link
          to={`/runs?batch=${batchName}`}
          className="flex items-center gap-1 text-xs text-muted transition-colors duration-150 hover:text-ink"
        >
          View all
          <ArrowUpRight size={13} aria-hidden />
        </Link>
      </div>
      <ul className="flex flex-col divide-y divide-line">
        {runs.map((r) => (
          <li key={r.run_id}>
            <Link
              to={`/runs/${r.run_id}`}
              className="grid grid-cols-[auto_1fr_auto] items-center gap-x-4 gap-y-1 rounded-lg px-2 py-2.5 transition-colors duration-150 hover:bg-surface-2 sm:grid-cols-[96px_1fr_auto_88px_60px]"
            >
              <span className="mono text-xs text-muted">{shortRunId(r.run_id)}</span>
              <span className="min-w-0">
                <span className="mono block truncate text-[12.5px] text-ink">{r.task_id}</span>
                <span className="block truncate text-xs text-muted">
                  {tasksById.get(r.task_id)?.question ?? ''}
                </span>
              </span>
              <OutcomePill outcome={r.outcome} />
              <span className="hidden sm:block">
                <ScoreBar value={r.f1} color="var(--cyan)" />
              </span>
              <span className="mono tnum hidden text-right text-xs text-muted sm:block">
                {formatMs(r.latency_ms)}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
