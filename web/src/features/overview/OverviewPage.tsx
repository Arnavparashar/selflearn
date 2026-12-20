import { useMemo, useState } from 'react';
import { useSnapshot } from '../../app/snapshotContext';
import { latestRuns } from '../../lib/stats';
import { HeroPanel } from './HeroPanel';
import { KpiRow } from './KpiRow';
import { OutcomeBreakdown } from './OutcomeBreakdown';
import { RecentRuns } from './RecentRuns';
import { StageInspector } from './StageInspector';

const RECENT = 7;

export function OverviewPage() {
  const { index, batches, activeBatch, tasksById } = useSnapshot();
  const [selectedId, setSelectedId] = useState('hunt');
  const stage = index.harness.find((s) => s.id === selectedId) ?? index.harness[0];

  const runs = useMemo(
    () =>
      latestRuns(index.runs, activeBatch.name).sort((a, b) =>
        a.started_at.localeCompare(b.started_at),
      ),
    [index.runs, activeBatch.name],
  );
  const recent = useMemo(() => [...runs].reverse().slice(0, RECENT), [runs]);

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-[24px] leading-tight font-semibold tracking-tight">Overview</h1>
        <p className="mt-1 max-w-2xl text-muted">
          How the agent is doing on the hunting tasks, and how the harness around it is built.
        </p>
      </div>

      <div className="grid grid-cols-12 gap-5">
        <div className="col-span-12 xl:col-span-8">
          <HeroPanel
            stages={index.harness}
            batch={activeBatch}
            taskCount={index.tasks.length}
            batchCount={batches.length}
            recent={recent}
            selectedId={selectedId}
            onSelect={setSelectedId}
          />
        </div>
        <div className="col-span-12 xl:col-span-4">
          {stage ? (
            <StageInspector stage={stage} index={index} batch={activeBatch} runs={runs} />
          ) : null}
        </div>
      </div>

      <KpiRow batch={activeBatch} batches={batches} allRuns={index.runs} />

      <div className="grid grid-cols-12 gap-5">
        <div className="col-span-12 xl:col-span-7">
          <RecentRuns runs={recent} tasksById={tasksById} batchName={activeBatch.name} />
        </div>
        <div className="col-span-12 xl:col-span-5">
          <OutcomeBreakdown runs={runs} />
        </div>
      </div>
    </div>
  );
}
