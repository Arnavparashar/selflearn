import { Clock, FlaskConical, Footprints, Percent, ShieldCheck } from 'lucide-react';
import { CountUp } from '../../components/CountUp';
import { KpiTile, type Delta } from '../../components/KpiTile';
import { formatMs, formatPoints } from '../../lib/format';
import {
  computeFlips,
  latestRuns,
  mean,
  passRate,
  previousBatch,
  runningPassRate,
  sameConfigBatch,
} from '../../lib/stats';
import type { Batch, RunSummary } from '../../schema/snapshot';

interface Props {
  batch: Batch;
  batches: readonly Batch[];
  allRuns: readonly RunSummary[];
}

function rateDelta(now: number, before: number | undefined): Delta | undefined {
  if (before === undefined) return undefined;
  const d = now - before;
  if (Math.abs(d) < 1e-9) return { label: '0.0 pts', direction: 'flat', good: null };
  return { label: formatPoints(d), direction: d > 0 ? 'up' : 'down', good: d > 0 };
}

/** The headline numbers for the active batch. */
export function KpiRow({ batch, batches, allRuns }: Props) {
  const runs = latestRuns(allRuns, batch.name).sort((a, b) =>
    a.started_at.localeCompare(b.started_at),
  );
  const prev = previousBatch(batches, batch);
  const prevRuns = prev ? latestRuns(allRuns, prev.name) : [];
  const test = runs.filter((r) => r.split === 'test');
  const prevTest = prevRuns.filter((r) => r.split === 'test');
  const twin = sameConfigBatch(batches, batch);
  const flips = twin ? computeFlips(allRuns, twin.name, batch.name).length : 0;

  const stepsDelta = prev
    ? ((): Delta | undefined => {
        const d = batch.mean_steps - prev.mean_steps;
        if (Math.abs(d) < 0.05) return { label: '0.0', direction: 'flat', good: null };
        return {
          label: `${d > 0 ? '+' : ''}${d.toFixed(1)}`,
          direction: d > 0 ? 'up' : 'down',
          good: d < 0,
        };
      })()
    : undefined;

  return (
    <div
      className="grid gap-4"
      style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))' }}
    >
      <KpiTile
        primary
        icon={Percent}
        label="Pass rate"
        value={<CountUp value={batch.pass_rate * 100} format={(n) => `${n.toFixed(1)}%`} />}
        sub={`${String(batch.passed)} of ${String(batch.tasks_finished)} tasks in ${batch.name}`}
        delta={rateDelta(batch.pass_rate, prev?.pass_rate)}
        spark={runningPassRate(runs)}
      />
      <KpiTile
        icon={ShieldCheck}
        label="Held-out test"
        value={<CountUp value={passRate(test) * 100} format={(n) => `${n.toFixed(1)}%`} />}
        sub={`${String(test.filter((r) => r.passed).length)} of ${String(test.length)} unseen-dataset tasks`}
        delta={prevTest.length > 0 ? rateDelta(passRate(test), passRate(prevTest)) : undefined}
        spark={runningPassRate(test)}
      />
      <KpiTile
        icon={Footprints}
        label="Steps per task"
        value={<CountUp value={batch.mean_steps} format={(n) => n.toFixed(1)} />}
        sub="mean tool calls, 15 allowed"
        delta={stepsDelta}
        spark={runs.map((r) => r.steps)}
      />
      <KpiTile
        icon={Clock}
        label="Time per task"
        value={<CountUp value={mean(runs.map((r) => r.latency_ms))} format={formatMs} />}
        sub="mean model time"
        spark={runs.map((r) => r.latency_ms)}
      />
      {twin ? (
        <KpiTile
          icon={FlaskConical}
          label="Noise floor"
          value={
            <CountUp
              value={flips}
              duration={500}
              format={(n) => `${String(Math.round(n))} ${Math.round(n) === 1 ? 'flip' : 'flips'}`}
            />
          }
          sub={`${twin.name} vs ${batch.name}, same config`}
        />
      ) : null}
    </div>
  );
}
