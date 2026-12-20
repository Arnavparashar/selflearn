import { useSnapshot } from '../../app/snapshotContext';
import { spanSeconds } from '../../lib/format';
import { latestRuns } from '../../lib/stats';
import { DatasetCard } from './DatasetCard';

export default function DatasetsPage() {
  const { index, activeBatch } = useSnapshot();
  const runs = latestRuns(index.runs, activeBatch.name);
  const maxSpan = Math.max(1, ...index.datasets.map((d) => spanSeconds(d.span_start, d.span_end)));
  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-[24px] leading-tight font-semibold tracking-tight">Datasets</h1>
        <p className="mt-1 max-w-2xl text-muted">
          The recorded attacks the agent hunts through. Each one is its own SQLite database and a
          different ATT&amp;CK tactic. Two are held out entirely for the final test.
        </p>
      </div>
      <div
        className="grid gap-5"
        style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 330px), 1fr))' }}
      >
        {index.datasets.map((d) => {
          const own = runs.filter((r) => r.dataset === d.id);
          return (
            <DatasetCard
              key={d.id}
              dataset={d}
              tasks={index.tasks.filter((t) => t.dataset === d.id)}
              maxSpanSeconds={maxSpan}
              passed={own.filter((r) => r.passed).length}
              total={own.length}
              batchName={activeBatch.name}
            />
          );
        })}
      </div>
    </div>
  );
}
