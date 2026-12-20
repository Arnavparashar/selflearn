import {
  CircleAlert,
  List,
  Send,
  Rows3,
  TableProperties,
  Terminal,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react';
import { Chip } from '../../components/Pills';
import { ResultTable } from '../../components/ResultTable';
import { SqlBlock } from '../../components/SqlBlock';
import { formatCompact, formatMs } from '../../lib/format';
import { parseObservation, type Observation } from '../../lib/observation';
import { outcomeMeta } from '../../lib/outcomes';
import type { Step } from '../../schema/snapshot';

const TOOL_ICONS: Record<string, LucideIcon> = {
  list_tables: List,
  describe_table: TableProperties,
  sample_rows: Rows3,
  run_sql: Terminal,
  submit_answer: Send,
};

/** The SQL text of a step's arguments, if the tool takes SQL. */
export function stepSql(step: Step): string | null {
  const sql = step.args['query'] ?? step.args['sql'];
  return typeof sql === 'string' ? sql : null;
}

function ObservationView({ obs }: { obs: Observation }) {
  if (obs.kind === 'error') {
    return (
      <div
        role="alert"
        className="flex gap-2.5 rounded-xl border border-submit-sql-error/30 bg-submit-sql-error/10 p-3 text-[12.5px] text-submit-sql-error"
      >
        <CircleAlert size={15} className="mt-0.5 shrink-0" aria-hidden />
        <span className="mono break-words whitespace-pre-wrap">{obs.message}</span>
      </div>
    );
  }
  if (obs.kind === 'table') {
    const verdict = obs.verdict ? outcomeMeta(obs.verdict) : null;
    return (
      <div className="flex flex-col gap-2">
        {verdict ? (
          <div className="text-[12.5px]" style={{ color: verdict.color }}>
            Submitted. Verdict: {verdict.label.toLowerCase()}.
          </div>
        ) : null}
        <ResultTable columns={obs.header} rows={obs.rows} />
        <div className="mono text-[11px] text-muted">{obs.footer}</div>
      </div>
    );
  }
  if (obs.kind === 'list') {
    return (
      <div className="flex flex-wrap gap-1.5">
        {obs.items.map((i) => (
          <Chip key={i} mono>
            {i}
          </Chip>
        ))}
      </div>
    );
  }
  return (
    <pre
      tabIndex={0}
      role="group"
      aria-label="Observation"
      className="mono max-h-48 overflow-auto rounded-xl border border-line bg-raised p-3 text-[12px] whitespace-pre-wrap text-muted"
    >
      {obs.text}
    </pre>
  );
}

interface Props {
  step: Step;
  active: boolean;
  last: boolean;
}

/** One agent step: the tool call (with SQL highlighted) and what came back. */
export function StepCard({ step, active, last }: Props) {
  const Icon = TOOL_ICONS[step.tool] ?? TriangleAlert;
  const sql = stepSql(step);
  const otherArgs = Object.entries(step.args).filter(([k]) => k !== 'query' && k !== 'sql');
  const submit = step.tool === 'submit_answer';
  return (
    <li
      id={`step-${String(step.index)}`}
      className="relative flex gap-4"
      aria-current={active ? 'step' : undefined}
    >
      <div className="flex flex-col items-center">
        <span
          className={`mono flex size-7 shrink-0 items-center justify-center rounded-full border text-[11px] ${
            active
              ? 'border-accent bg-accent/20 text-accent-text'
              : 'border-line-strong bg-surface-2 text-muted'
          }`}
        >
          {step.index}
        </span>
        {last ? null : <span aria-hidden className="mt-1 w-px flex-1 bg-line" />}
      </div>
      <div
        className={`mb-4 min-w-0 flex-1 rounded-2xl border p-4 transition-colors duration-150 ${
          active ? 'border-accent/50 bg-surface-2' : 'border-line bg-surface'
        }`}
      >
        <header className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="flex items-center gap-2 text-[13px] font-medium">
            <Icon size={15} className={submit ? 'text-orange' : 'text-accent-text'} aria-hidden />
            <span className="mono">{step.tool}</span>
          </span>
          {otherArgs.map(([k, v]) => (
            <Chip key={k} mono>
              {k}: {String(v)}
            </Chip>
          ))}
          <span className="mono tnum ml-auto text-[11px] text-muted">
            {formatMs(step.latency_ms)} · {formatCompact(step.prompt_tokens)} in ·{' '}
            {formatCompact(step.completion_tokens)} out
          </span>
        </header>

        {step.thought ? (
          <details className="mb-3 rounded-xl border border-line bg-raised/60 px-3 py-2 text-[12.5px] text-muted">
            <summary className="cursor-pointer text-ink/80">Thought</summary>
            <p className="mt-2 whitespace-pre-wrap">{step.thought}</p>
          </details>
        ) : null}

        {sql ? <SqlBlock sql={sql} className="mb-3" /> : null}
        <ObservationView obs={parseObservation(step.observation)} />
      </div>
    </li>
  );
}
