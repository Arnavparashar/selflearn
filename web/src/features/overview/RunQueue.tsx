import { Link } from 'react-router-dom';
import { Dot } from '../../components/Pills';
import { shortRunId } from '../../lib/format';
import { outcomeMeta } from '../../lib/outcomes';
import type { RunSummary } from '../../schema/snapshot';

function QueueChips({ runs, hidden = false }: { runs: readonly RunSummary[]; hidden?: boolean }) {
  return (
    <ul className="flex shrink-0 items-center gap-2 pr-2" aria-hidden={hidden || undefined}>
      {runs.map((r) => (
        <li key={r.run_id}>
          <Link
            to={`/runs/${r.run_id}`}
            tabIndex={hidden ? -1 : undefined}
            className="mono flex items-center gap-2 rounded-full border border-line bg-surface/70 px-3 py-1 text-[11px] whitespace-nowrap text-muted transition-colors duration-150 hover:border-line-strong hover:text-ink"
          >
            <Dot color={outcomeMeta(r.outcome).color} />
            <span className="text-ink/90">{shortRunId(r.run_id)}</span>
            <span>{r.task_id}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** The most recent runs drifting past like an in-flight queue. Hover to pause. */
export function RunQueue({ runs }: { runs: readonly RunSummary[] }) {
  if (runs.length === 0) return null;
  return (
    <div
      className="relative overflow-hidden"
      style={{
        maskImage: 'linear-gradient(90deg, transparent, black 6%, black 94%, transparent)',
      }}
    >
      <div className="marquee flex w-max hover:[animation-play-state:paused]">
        <QueueChips runs={runs} />
        <QueueChips runs={runs} hidden />
      </div>
    </div>
  );
}
