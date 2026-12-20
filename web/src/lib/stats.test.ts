import { describe, expect, it } from 'vitest';
import { makeIndex } from '../test/fixture';
import {
  computeFlips,
  distinct,
  EMPTY_FILTERS,
  filterRuns,
  latestRuns,
  mean,
  outcomeCounts,
  passRate,
  previousBatch,
  rateBy,
  runningPassRate,
  sameConfigBatch,
  sortedBatches,
  SPLITS,
} from './stats';

const index = makeIndex();
const runs = index.runs;
const [b0, b1, b2] = index.batches;
if (!b0 || !b1 || !b2) throw new Error('fixture needs three batches');

describe('basic aggregates', () => {
  it('computes pass rate and mean, with zero for empty input', () => {
    expect(passRate(latestRuns(runs, 'b0'))).toBe(0.5);
    expect(passRate([])).toBe(0);
    expect(mean([1, 2, 3])).toBe(2);
    expect(mean([])).toBe(0);
  });

  it('keeps only latest runs, optionally for one batch', () => {
    const extra = { ...runs[0], run_id: 'old', is_latest: false } as (typeof runs)[number];
    expect(latestRuns([...runs, extra])).toHaveLength(runs.length);
    expect(latestRuns(runs, 'b1')).toHaveLength(4);
  });

  it('counts every outcome, including the ones that did not occur', () => {
    const counts = outcomeCounts(latestRuns(runs, 'b2'));
    expect(counts).toMatchObject({ passed: 2, wrong_result: 1, step_limit: 1, llm_error: 0 });
  });

  it('groups pass rate by split, in the order given', () => {
    const rows = rateBy(latestRuns(runs, 'b0'), SPLITS, (r) => r.split);
    expect(rows.map((r) => r.key)).toEqual(['learning', 'regression', 'test']);
    expect(rows.map((r) => r.passed)).toEqual([1, 0, 1]);
    expect(rows[2]).toMatchObject({ total: 2, rate: 0.5 });
  });

  it('gives a running pass rate for sparklines', () => {
    expect(runningPassRate(latestRuns(runs, 'b0'))).toEqual([1, 0.5, 1 / 3, 0.5]);
  });

  it('lists distinct values sorted', () => {
    expect(distinct(runs, (r) => r.dataset)).toEqual(['ds1', 'ds2']);
  });
});

describe('filterRuns', () => {
  const base = { ...EMPTY_FILTERS };
  it('returns everything with empty filters, and treats "all" as no batch filter', () => {
    expect(filterRuns(runs, base)).toHaveLength(12);
    expect(filterRuns(runs, { ...base, batch: 'all' })).toHaveLength(12);
  });

  it('applies each filter', () => {
    expect(filterRuns(runs, { ...base, batch: 'b2' })).toHaveLength(4);
    expect(filterRuns(runs, { ...base, batch: 'b2', split: 'test' })).toHaveLength(2);
    expect(filterRuns(runs, { ...base, tier: 'hard' })).toHaveLength(3);
    expect(filterRuns(runs, { ...base, dataset: 'ds1' })).toHaveLength(6);
    expect(filterRuns(runs, { ...base, tactic: 'TA0007' })).toHaveLength(6);
    expect(filterRuns(runs, { ...base, outcome: 'step_limit' })).toHaveLength(2);
  });

  it('combines filters and matches the search on task or run id, ignoring case', () => {
    expect(filterRuns(runs, { ...base, batch: 'b2', outcome: 'passed' })).toHaveLength(2);
    expect(filterRuns(runs, { ...base, q: 'T3' })).toHaveLength(3);
    expect(filterRuns(runs, { ...base, q: 'run_b1_t2' })).toHaveLength(1);
    expect(filterRuns(runs, { ...base, q: 'zzz' })).toHaveLength(0);
  });
});

describe('computeFlips', () => {
  it('lists the tasks whose outcome differs between two batches, sorted by task', () => {
    const flips = computeFlips(runs, 'b0', 'b1');
    expect(flips.map((f) => f.taskId)).toEqual(['t2', 't3']);
    expect(flips[0]?.from.outcome).toBe('wrong_result');
    expect(flips[0]?.to.outcome).toBe('passed');
  });

  it('finds the single noise flip between the two same-config batches', () => {
    expect(computeFlips(runs, 'b1', 'b2').map((f) => f.taskId)).toEqual(['t2']);
  });

  it('is empty when comparing a batch with itself or an unknown batch', () => {
    expect(computeFlips(runs, 'b1', 'b1')).toEqual([]);
    expect(computeFlips(runs, 'b1', 'nope')).toEqual([]);
  });
});

describe('batch helpers', () => {
  it('finds the other batch that ran the same configuration', () => {
    expect(sameConfigBatch(index.batches, b2)?.name).toBe('b1');
    expect(sameConfigBatch(index.batches, b1)?.name).toBe('b2');
    expect(sameConfigBatch(index.batches, b0)).toBeUndefined();
  });

  it('does not match batches with a different number of finished tasks', () => {
    const small = { ...b1, name: 'small', tasks_finished: 1 };
    expect(sameConfigBatch([b2, small], b2)).toBeUndefined();
  });

  it('orders batches and finds the previous one', () => {
    expect(sortedBatches([b2, b0, b1]).map((b) => b.name)).toEqual(['b0', 'b1', 'b2']);
    expect(previousBatch(index.batches, b2)?.name).toBe('b1');
    expect(previousBatch(index.batches, b0)).toBeUndefined();
  });
});
