import {
  createColumnHelper,
  createSortedRowModel,
  rowSortingFeature,
  sortFn_basic,
  sortFn_text,
  tableFeatures,
} from '@tanstack/react-table';
import { Link } from 'react-router-dom';
import { Chip, OutcomePill, ScoreBar } from '../../components/Pills';
import { formatCompact, formatMs, humanize, shortRunId } from '../../lib/format';
import type { RunSummary } from '../../schema/snapshot';

export const runFeatures = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
});

const helper = createColumnHelper<typeof runFeatures, RunSummary>();

/** Outcome order for sorting: passed first, then the failures from most to least informative. */
const OUTCOME_RANK: Record<string, number> = {
  passed: 0,
  wrong_result: 1,
  submit_sql_error: 2,
  step_limit: 3,
  context_budget: 4,
  llm_error: 5,
};

const TIER_RANK: Record<string, number> = { easy: 0, medium: 1, hard: 2 };

const batchColumn = helper.accessor('batch', {
  header: 'Batch',
  sortFn: sortFn_text,
  cell: (info) => <span className="mono text-[12px] text-muted">{info.getValue()}</span>,
});

const columns = [
  helper.accessor('run_id', {
    header: 'Run',
    sortFn: sortFn_text,
    cell: (info) => (
      <Link
        to={`/runs/${info.getValue()}`}
        className="mono text-[12px] text-accent-text underline-offset-2 hover:underline"
      >
        {shortRunId(info.getValue())}
      </Link>
    ),
  }),
  helper.accessor('task_id', {
    header: 'Task',
    sortFn: sortFn_text,
    cell: (info) => <span className="mono text-[12px] text-ink">{info.getValue()}</span>,
  }),
  helper.accessor('split', {
    header: 'Split',
    sortFn: sortFn_text,
    cell: (info) => <Chip>{info.getValue()}</Chip>,
  }),
  helper.accessor((r) => TIER_RANK[r.tier] ?? 0, {
    id: 'tier',
    header: 'Tier',
    sortFn: sortFn_basic,
    cell: (info) => <span className="text-[12px] text-muted">{info.row.original.tier}</span>,
  }),
  helper.accessor('dataset', {
    header: 'Dataset',
    sortFn: sortFn_text,
    cell: (info) => (
      <span className="flex max-w-[210px] items-center gap-2 text-[12px] text-muted">
        <span className="mono shrink-0 text-[11px] text-accent-text">
          {info.row.original.tactic}
        </span>
        <span className="truncate" title={info.getValue()}>
          {humanize(info.getValue())}
        </span>
      </span>
    ),
  }),
  helper.accessor((r) => OUTCOME_RANK[r.outcome] ?? 9, {
    id: 'outcome',
    header: 'Outcome',
    sortFn: sortFn_basic,
    cell: (info) => <OutcomePill outcome={info.row.original.outcome} />,
  }),
  helper.accessor('steps', {
    header: 'Steps',
    sortFn: sortFn_basic,
    cell: (info) => <span className="mono tnum text-[12px]">{info.getValue()}</span>,
  }),
  helper.accessor((r) => r.prompt_tokens + r.completion_tokens, {
    id: 'tokens',
    header: 'Tokens',
    sortFn: sortFn_basic,
    cell: (info) => (
      <span className="mono tnum text-[12px] text-muted">{formatCompact(info.getValue())}</span>
    ),
  }),
  helper.accessor('latency_ms', {
    header: 'Time',
    sortFn: sortFn_basic,
    cell: (info) => (
      <span className="mono tnum text-[12px] text-muted">{formatMs(info.getValue())}</span>
    ),
  }),
  helper.accessor('f1', {
    header: 'F1',
    sortFn: sortFn_basic,
    cell: (info) => <ScoreBar value={info.getValue()} color="var(--cyan)" />,
  }),
];

/** Columns for one batch (the batch column would repeat the same value on every row). */
export const runColumns = helper.columns(columns);

/** Columns for the all-batches view, with the batch column after the task. */
export const runColumnsWithBatch = helper.columns([
  ...columns.slice(0, 2),
  batchColumn,
  ...columns.slice(2),
]);
