import { useMemo } from 'react';
import { Dot } from '../../components/Pills';
import { formatCompact, formatMs, formatPct } from '../../lib/format';
import type { Batch, RunSummary, Stage } from '../../schema/snapshot';
import { HarnessGraph } from './HarnessGraph';
import { RunQueue } from './RunQueue';

interface Props {
  stages: readonly Stage[];
  batch: Batch;
  taskCount: number;
  batchCount: number;
  recent: readonly RunSummary[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="text-right">
      <div className="eyebrow !text-[9.5px]">{label}</div>
      <div className="mono tnum text-[15px] text-ink">{value}</div>
    </div>
  );
}

/** The hero card: the harness graph with the title, three live-style stats and the run queue. */
export function HeroPanel({
  stages,
  batch,
  taskCount,
  batchCount,
  recent,
  selectedId,
  onSelect,
}: Props) {
  const sr = useMemo(
    () =>
      stages
        .map(
          (s) =>
            `${s.name}: ${s.status === 'built' ? 'built' : `planned for ${s.milestone ?? 'later'}`}`,
        )
        .join('; '),
    [stages],
  );
  return (
    <section
      aria-label="Self-evolving harness"
      className="hero-bg relative isolate h-[480px] overflow-hidden rounded-[20px] border border-line md:h-[540px]"
    >
      <HarnessGraph
        stages={stages}
        runCount={batch.tasks_finished}
        selectedId={selectedId}
        onSelect={onSelect}
      />
      <p className="sr-only">Harness stages. {sr}.</p>

      <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between gap-4 p-5">
        <div>
          <div className="eyebrow flex items-center gap-2 !text-cyan">
            <Dot color="var(--cyan)" glow />
            Run relay
          </div>
          <h2 className="mt-1.5 text-[22px] leading-tight font-semibold tracking-tight">
            Self-evolving harness
          </h2>
          <p className="mt-1 text-xs text-muted">
            {taskCount} tasks · {batchCount} batches · {batch.name}
          </p>
        </div>
        <div className="hidden gap-6 sm:flex">
          <Stat label="Latency" value={formatMs(batch.mean_latency_ms)} />
          <Stat
            label="Tokens / run"
            value={formatCompact(batch.mean_prompt_tokens + batch.mean_completion_tokens)}
          />
          <Stat label="Pass rate" value={formatPct(batch.pass_rate)} />
        </div>
      </div>

      <div className="absolute inset-x-0 bottom-0 flex flex-col gap-3 pb-4">
        <div className="flex items-center gap-5 px-5 text-[11px] text-muted">
          <Legend color="var(--edge-handoff)" label="Handoff" />
          <Legend color="var(--edge-tool)" label="Tool call" />
          <Legend color="var(--edge-verdict)" label="Verdict" />
        </div>
        <RunQueue runs={recent} />
      </div>
    </section>
  );
}

function Legend({ color, label }: { color: string; label: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span
        aria-hidden
        className="h-[2px] w-4 rounded-full"
        style={{ background: color, boxShadow: `0 0 6px ${color}` }}
      />
      {label}
    </span>
  );
}
