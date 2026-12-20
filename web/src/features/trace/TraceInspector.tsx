import { Gauge, Info } from 'lucide-react';
import { Chip, OutcomePill, ScoreBar } from '../../components/Pills';
import { InspectorPanel } from '../../components/InspectorPanel';
import { formatCompact, formatDuration, formatMs, formatTime } from '../../lib/format';
import type { RunDetail } from '../../schema/snapshot';

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-line/60 py-1.5 last:border-0">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mono truncate text-right text-[12px] text-ink">{value}</dd>
    </div>
  );
}

/** Run metadata in the shared inspector pattern. */
export function TraceInspector({ run }: { run: RunDetail }) {
  const tools = [...new Set(run.steps_detail.map((s) => s.tool))];
  const last = run.steps_detail[run.steps_detail.length - 1];
  return (
    <InspectorPanel
      eyebrow="Run"
      title={run.run_id}
      badge={<OutcomePill outcome={run.outcome} />}
      subtitle={<span className="mono">{run.batch}</span>}
      stats={[
        { label: 'Steps', value: String(run.steps) },
        { label: 'Tokens', value: formatCompact(run.prompt_tokens + run.completion_tokens) },
        { label: 'Latency', value: formatMs(run.latency_ms) },
      ]}
      chips={tools.map((t) => (
        <Chip key={t} mono>
          {t}
        </Chip>
      ))}
      tabs={[
        {
          id: 'meta',
          label: 'Run details',
          icon: Info,
          content: (
            <dl>
              <Row label="Model" value={run.actor_model} />
              <Row label="Prompt version" value={run.prompt_version} />
              <Row label="Mode" value={run.mode} />
              <Row label="Memory version" value={String(run.memory_version)} />
              <Row label="Started" value={formatTime(run.started_at)} />
              <Row label="Wall time" value={formatDuration(run.wall_s)} />
              <Row label="Prompt tokens" value={String(run.prompt_tokens)} />
              <Row label="Completion tokens" value={String(run.completion_tokens)} />
            </dl>
          ),
        },
        {
          id: 'scores',
          label: 'Scores',
          icon: Gauge,
          content: (
            <dl className="flex flex-col gap-2.5">
              {(
                [
                  ['Precision', run.verification.precision],
                  ['Recall', run.verification.recall],
                  ['F1', run.verification.f1],
                ] as const
              ).map(([label, value]) => (
                <div key={label} className="flex items-center justify-between">
                  <dt className="text-xs text-muted">{label}</dt>
                  <dd>
                    <ScoreBar value={value} color="var(--cyan)" />
                  </dd>
                </div>
              ))}
            </dl>
          ),
        },
      ]}
      output={last ? { text: last.observation.slice(0, 700) } : undefined}
    />
  );
}
