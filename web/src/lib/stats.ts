import type { Batch, RunSummary, Split, Tier } from '../schema/snapshot';
import { OUTCOMES } from './outcomes';

export interface RunFilters {
  batch: string;
  split: string;
  tier: string;
  dataset: string;
  tactic: string;
  outcome: string;
  q: string;
}

export const EMPTY_FILTERS: RunFilters = {
  batch: '',
  split: '',
  tier: '',
  dataset: '',
  tactic: '',
  outcome: '',
  q: '',
};

/** Runs that are the latest finished run of their task in their batch. */
export function latestRuns(runs: readonly RunSummary[], batch?: string): RunSummary[] {
  return runs.filter((r) => r.is_latest && (batch === undefined || r.batch === batch));
}

export function passRate(runs: readonly RunSummary[]): number {
  return runs.length === 0 ? 0 : runs.filter((r) => r.passed).length / runs.length;
}

export function mean(values: readonly number[]): number {
  return values.length === 0 ? 0 : values.reduce((a, b) => a + b, 0) / values.length;
}

/** Filter runs by every non-empty field; `q` matches the run id or task id, case-insensitively. */
export function filterRuns(runs: readonly RunSummary[], f: RunFilters): RunSummary[] {
  const q = f.q.trim().toLowerCase();
  return runs.filter(
    (r) =>
      (f.batch === '' || f.batch === 'all' || r.batch === f.batch) &&
      (f.split === '' || r.split === f.split) &&
      (f.tier === '' || r.tier === f.tier) &&
      (f.dataset === '' || r.dataset === f.dataset) &&
      (f.tactic === '' || r.tactic === f.tactic) &&
      (f.outcome === '' || r.outcome === f.outcome) &&
      (q === '' || r.task_id.toLowerCase().includes(q) || r.run_id.toLowerCase().includes(q)),
  );
}

export function outcomeCounts(runs: readonly RunSummary[]): Record<string, number> {
  const counts: Record<string, number> = Object.fromEntries(OUTCOMES.map((o) => [o, 0]));
  for (const r of runs) counts[r.outcome] = (counts[r.outcome] ?? 0) + 1;
  return counts;
}

/** Pass rate for each distinct key, in the order given by `keys`. */
export function rateBy<K extends string>(
  runs: readonly RunSummary[],
  keys: readonly K[],
  keyOf: (r: RunSummary) => string,
): { key: K; passed: number; total: number; rate: number }[] {
  return keys.map((key) => {
    const group = runs.filter((r) => keyOf(r) === key);
    const passed = group.filter((r) => r.passed).length;
    return {
      key,
      passed,
      total: group.length,
      rate: group.length === 0 ? 0 : passed / group.length,
    };
  });
}

export const SPLITS: readonly Split[] = ['learning', 'regression', 'test'];
export const TIERS: readonly Tier[] = ['easy', 'medium', 'hard'];

export interface Flip {
  taskId: string;
  from: RunSummary;
  to: RunSummary;
}

/** Tasks whose outcome differs between two batches (latest finished run of each task). */
export function computeFlips(runs: readonly RunSummary[], a: string, b: string): Flip[] {
  const fromA = new Map(latestRuns(runs, a).map((r) => [r.task_id, r]));
  const flips: Flip[] = [];
  for (const to of latestRuns(runs, b)) {
    const from = fromA.get(to.task_id);
    if (from && from.outcome !== to.outcome) flips.push({ taskId: to.task_id, from, to });
  }
  return flips.sort((x, y) => x.taskId.localeCompare(y.taskId));
}

/** The most recent earlier batch that ran the same inputs, or undefined. */
export function sameConfigBatch(batches: readonly Batch[], target: Batch): Batch | undefined {
  return [...batches]
    .filter(
      (b) =>
        b.name !== target.name &&
        b.input_fingerprint === target.input_fingerprint &&
        b.tasks_finished === target.tasks_finished,
    )
    .sort((x, y) => y.started_at.localeCompare(x.started_at))[0];
}

/** Batches in start order. */
export function sortedBatches(batches: readonly Batch[]): Batch[] {
  return [...batches].sort(
    (x, y) => x.started_at.localeCompare(y.started_at) || x.name.localeCompare(y.name),
  );
}

/** The batch before `target` in start order, or undefined. */
export function previousBatch(batches: readonly Batch[], target: Batch): Batch | undefined {
  const ordered = sortedBatches(batches);
  const i = ordered.findIndex((b) => b.name === target.name);
  return i > 0 ? ordered[i - 1] : undefined;
}

/** Running pass rate after each run, for a sparkline. */
export function runningPassRate(runs: readonly RunSummary[]): number[] {
  let passed = 0;
  return runs.map((r, i) => {
    passed += r.passed ? 1 : 0;
    return passed / (i + 1);
  });
}

/** Distinct values of a run field, sorted. */
export function distinct(runs: readonly RunSummary[], pick: (r: RunSummary) => string): string[] {
  return [...new Set(runs.map(pick))].sort();
}
