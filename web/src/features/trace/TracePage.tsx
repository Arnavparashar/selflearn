import { ArrowLeft } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useSnapshot } from '../../app/snapshotContext';
import { ErrorScreen } from '../../app/ErrorScreen';
import { Chip, OutcomePill } from '../../components/Pills';
import { Skeleton } from '../../components/Skeleton';
import { humanize } from '../../lib/format';
import { useRunDetail } from '../../lib/useRunDetail';
import type { RunDetail } from '../../schema/snapshot';
import { ResultsCompare } from './ResultsCompare';
import { StepCard } from './StepCard';
import { TraceInspector } from './TraceInspector';

function TraceSkeleton() {
  return (
    <div className="grid grid-cols-12 gap-5" role="status" aria-label="Loading the run">
      <div className="col-span-12 flex flex-col gap-4 xl:col-span-8">
        <Skeleton className="h-24 rounded-2xl" />
        <Skeleton className="h-52 rounded-2xl" />
        <Skeleton className="h-52 rounded-2xl" />
      </div>
      <Skeleton className="col-span-12 h-96 rounded-2xl xl:col-span-4" />
    </div>
  );
}

function isTyping(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName);
}

/** `j` and `k` move between steps and `Esc` returns to the runs table. */
function useStepKeys(stepCount: number): number {
  const navigate = useNavigate();
  const [active, setActive] = useState(0);
  const move = useCallback(
    (to: number) => {
      const next = Math.min(stepCount - 1, Math.max(0, to));
      setActive(next);
      const el = document.getElementById(`step-${String(next + 1)}`);
      const smooth = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      el?.scrollIntoView({ block: 'center', behavior: smooth ? 'smooth' : 'auto' });
    },
    [stepCount],
  );
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || isTyping(e.target)) return;
      if (e.key === 'j') move(active + 1);
      else if (e.key === 'k') move(active - 1);
      else if (e.key === 'Escape') void navigate('/runs');
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
    };
  }, [active, move, navigate]);
  return active;
}

function TraceBody({ run }: { run: RunDetail }) {
  const { tasksById, index } = useSnapshot();
  const task = tasksById.get(run.task_id);
  const dataset = index.datasets.find((d) => d.id === run.dataset);
  const active = useStepKeys(run.steps_detail.length);
  return (
    <div className="flex flex-col gap-5">
      <div>
        <Link
          to="/runs"
          className="mb-3 inline-flex items-center gap-1.5 text-xs text-muted transition-colors duration-150 hover:text-ink"
        >
          <ArrowLeft size={13} aria-hidden />
          Runs
          <kbd className="mono ml-1 rounded border border-line px-1 text-[10px]">Esc</kbd>
        </Link>
        <h1 className="max-w-4xl text-[22px] leading-snug font-semibold tracking-tight">
          {task?.question ?? run.task_id}
        </h1>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <OutcomePill outcome={run.outcome} />
          <Chip mono>{run.task_id}</Chip>
          <Chip>{humanize(run.dataset)}</Chip>
          <Chip tone="accent">
            {run.tactic}
            {dataset ? ` ${dataset.tactic_name}` : ''}
          </Chip>
          <Chip>{run.tier}</Chip>
          <Chip>{run.split} split</Chip>
          {task?.ordered ? <Chip>row order counts</Chip> : null}
        </div>
      </div>

      <div className="grid grid-cols-12 gap-5">
        <div className="col-span-12 flex min-w-0 flex-col gap-5 xl:col-span-8">
          <section aria-labelledby="steps">
            <h2 id="steps" className="mb-4 text-sm font-medium">
              Steps <span className="mono text-muted">({run.steps_detail.length})</span>
              <span className="ml-3 text-xs font-normal text-muted">
                <kbd className="mono rounded border border-line px-1">j</kbd>{' '}
                <kbd className="mono rounded border border-line px-1">k</kbd> to move
              </span>
            </h2>
            <ol className="m-0 list-none p-0">
              {run.steps_detail.map((s, i) => (
                <StepCard
                  key={s.index}
                  step={s}
                  active={i === active}
                  last={i === run.steps_detail.length - 1}
                />
              ))}
            </ol>
          </section>
          <ResultsCompare run={run} />
        </div>
        <div className="col-span-12 xl:col-span-4">
          <div className="xl:sticky xl:top-20">
            <TraceInspector run={run} />
          </div>
        </div>
      </div>
    </div>
  );
}

export default function TracePage() {
  const { runId = '' } = useParams();
  const { runsById } = useSnapshot();
  const state = useRunDetail(runId);

  if (!runsById.has(runId)) {
    return (
      <ErrorScreen
        title="This run is not in the snapshot"
        message={`There is no run called ${runId}. It may be in a batch that was left out of the export.`}
        action={{
          label: 'Back to runs',
          onClick: () => {
            window.location.hash = '#/runs';
          },
        }}
      />
    );
  }
  if (state.status === 'loading') return <TraceSkeleton />;
  if (state.status === 'error') {
    return (
      <ErrorScreen
        title="The run could not be loaded"
        message={state.error.message}
        detail={state.error.detail}
      />
    );
  }
  return <TraceBody run={state.run} />;
}
