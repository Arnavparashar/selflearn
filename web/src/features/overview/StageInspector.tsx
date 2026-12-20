import { Activity, Info } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Chip } from '../../components/Pills';
import { InspectorPanel } from '../../components/InspectorPanel';
import { formatMs, formatPct } from '../../lib/format';
import { mean } from '../../lib/stats';
import type { Batch, Index, RunSummary, Stage } from '../../schema/snapshot';

const HUNT_TOOLS = ['list_tables', 'describe_table', 'sample_rows', 'run_sql', 'submit_answer'];
const GATE1_CHECKS = ['size', 'not_duplicate', 'no_literals', 'no_gold_leak'];

interface Ctx {
  index: Index;
  batch: Batch;
  runs: readonly RunSummary[];
}

type Stat = { label: string; value: string };

function stats(stage: Stage, { index, batch, runs }: Ctx): Stat[] {
  const state =
    stage.status === 'planned'
      ? 'planned'
      : runs.length > 0 && ['hunt', 'verify'].includes(stage.id)
        ? 'active'
        : 'idle';
  switch (stage.id) {
    case 'hunt':
      return [
        { label: 'Runs', value: String(runs.length) },
        { label: 'Mean steps', value: batch.mean_steps.toFixed(1) },
        { label: 'Latency', value: formatMs(mean(runs.map((r) => r.latency_ms))) },
      ];
    case 'verify':
      return [
        { label: 'Pass rate', value: formatPct(batch.pass_rate) },
        { label: 'Passed', value: String(batch.passed) },
        { label: 'Failed', value: String(batch.tasks_finished - batch.passed) },
      ];
    case 'memory':
      return [
        { label: 'Versions', value: String(index.memory?.current_version ?? 0) },
        { label: 'Items', value: String(index.memory?.items.length ?? 0) },
        { label: 'State', value: state },
      ];
    case 'retrieve':
      return [
        { label: 'Items found', value: '0' },
        { label: 'Runs using it', value: String(runs.filter((r) => r.memory_version > 0).length) },
        { label: 'State', value: state },
      ];
    case 'gate1':
      return [
        { label: 'Checks', value: String(GATE1_CHECKS.length) },
        { label: 'Decisions', value: '0' },
        { label: 'State', value: state },
      ];
    default:
      return [
        { label: 'Milestone', value: stage.milestone ?? 'none' },
        { label: 'Component', value: stage.component },
        { label: 'State', value: state },
      ];
  }
}

function chips(stage: Stage): string[] {
  if (stage.id === 'hunt') return HUNT_TOOLS;
  if (stage.id === 'gate1') return GATE1_CHECKS;
  if (stage.id === 'verify') return ['multiset compare', 'column names ignored'];
  return [];
}

function lastOutput(stage: Stage, runs: readonly RunSummary[]): string {
  const latest = runs[runs.length - 1];
  if (stage.status === 'planned') {
    return `Not built yet.\nPlanned for ${stage.milestone ?? 'a later milestone'} (see docs/architecture.md, section 10).`;
  }
  if (stage.id === 'hunt' && latest) {
    return `${latest.run_id}\n${latest.task_id} ended in ${latest.outcome} after ${String(latest.steps)} steps`;
  }
  if (stage.id === 'verify' && latest) {
    return `${latest.run_id}\nprecision ${latest.precision.toFixed(2)}  recall ${latest.recall.toFixed(2)}  f1 ${latest.f1.toFixed(2)}`;
  }
  return stage.module ?? 'No output yet.';
}

/** The inspector for the selected harness stage. */
export function StageInspector({ stage, index, batch, runs }: { stage: Stage } & Ctx) {
  const ctx = { index, batch, runs };
  const planned = stage.status === 'planned';
  return (
    <InspectorPanel
      key={stage.id}
      eyebrow={`Stage · ${stage.component}`}
      title={stage.name}
      badge={
        <Chip tone={planned ? 'neutral' : 'cyan'}>
          {planned ? `Planned · ${stage.milestone ?? ''}` : 'Built'}
        </Chip>
      }
      subtitle={stage.module ? <span className="mono">{stage.module}</span> : 'Not built yet'}
      stats={stats(stage, ctx)}
      chips={chips(stage).map((c) => (
        <Chip key={c} mono>
          {c}
        </Chip>
      ))}
      tabs={[
        {
          id: 'about',
          label: 'About this stage',
          icon: Info,
          content: <p className="text-[13px] leading-relaxed text-muted">{stage.description}</p>,
        },
        {
          id: 'related',
          label: 'Related runs',
          icon: Activity,
          content: (
            <p className="text-[13px] leading-relaxed text-muted">
              {stage.id === 'hunt' || stage.id === 'verify' ? (
                <>
                  Every run in <span className="mono text-ink">{batch.name}</span> passed through
                  this stage.{' '}
                  <Link
                    className="text-accent-text underline-offset-2 hover:underline"
                    to={`/runs?batch=${batch.name}`}
                  >
                    Open the runs
                  </Link>
                </>
              ) : (
                'No run has used this stage yet.'
              )}
            </p>
          ),
        },
      ]}
      output={{ text: lastOutput(stage, runs) }}
      className="xl:h-[540px] xl:overflow-y-auto"
    />
  );
}
