import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Chip, OutcomePill } from '../../components/Pills';
import type { Flip } from '../../lib/stats';
import type { Task } from '../../schema/snapshot';

interface Props {
  flips: Flip[];
  tasksById: ReadonlyMap<string, Task>;
  a: string;
  b: string;
  sameConfig: boolean;
}

/** Every task whose outcome differs between the two batches. */
export function FlipTable({ flips, tasksById, a, b, sameConfig }: Props) {
  return (
    <section aria-labelledby="flips" className="card overflow-hidden">
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-line p-5">
        <h2 id="flips" className="text-sm font-medium">
          Tasks that changed outcome
          <span className="mono ml-2 text-muted">{flips.length}</span>
        </h2>
        {sameConfig ? (
          <Chip tone="cyan">Same configuration, so this is run-to-run noise</Chip>
        ) : null}
      </div>
      {flips.length === 0 ? (
        <p className="p-6 text-center text-muted">
          No task changed outcome between {a} and {b}.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left">
            <thead>
              <tr className="text-[11px] tracking-wide text-muted uppercase">
                <th scope="col" className="px-5 py-2.5 font-medium">
                  Task
                </th>
                <th scope="col" className="px-3 py-2.5 font-medium">
                  Tier
                </th>
                <th scope="col" className="px-3 py-2.5 font-medium">
                  Split
                </th>
                <th scope="col" className="px-3 py-2.5 font-medium">
                  Outcome change
                </th>
              </tr>
            </thead>
            <tbody>
              {flips.map((f) => {
                const gained = !f.from.passed && f.to.passed;
                const lost = f.from.passed && !f.to.passed;
                return (
                  <tr key={f.taskId} className="border-t border-line/60">
                    <td className="px-5 py-2.5">
                      <div className="mono text-[12px] text-ink">{f.taskId}</div>
                      <div className="max-w-[360px] truncate text-xs text-muted">
                        {tasksById.get(f.taskId)?.question}
                      </div>
                    </td>
                    <td className="px-3 py-2.5 text-xs text-muted">{f.to.tier}</td>
                    <td className="px-3 py-2.5">
                      <Chip>{f.to.split}</Chip>
                    </td>
                    <td className="px-3 py-2.5">
                      <span className="flex flex-wrap items-center gap-2">
                        <Link to={`/runs/${f.from.run_id}`} aria-label={`${a} run of ${f.taskId}`}>
                          <OutcomePill outcome={f.from.outcome} />
                        </Link>
                        <ArrowRight size={13} className="text-muted" aria-hidden />
                        <Link to={`/runs/${f.to.run_id}`} aria-label={`${b} run of ${f.taskId}`}>
                          <OutcomePill outcome={f.to.outcome} />
                        </Link>
                        {gained ? <Chip tone="cyan">gained a pass</Chip> : null}
                        {lost ? <Chip tone="orange">lost a pass</Chip> : null}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
