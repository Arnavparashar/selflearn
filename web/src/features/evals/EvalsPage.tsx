import { useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useSnapshot } from '../../app/snapshotContext';
import { formatPct } from '../../lib/format';
import { computeFlips, latestRuns, rateBy, SPLITS, TIERS } from '../../lib/stats';
import type { Batch } from '../../schema/snapshot';
import { BatchPicker } from './BatchPicker';
import { DatasetMatrix } from './DatasetMatrix';
import { FlipTable } from './FlipTable';
import { GroupedBars, type BarDatum } from './GroupedBars';
import { OutcomeCompare } from './OutcomeCompare';

/**
 * The first batch to compare against `target`: the most recent earlier batch that ran something
 * different (so the comparison shows a real change), else the one just before it.
 */
export function defaultBaseline(batches: readonly Batch[], target: Batch): Batch {
  const earlier = batches.filter((b) => b.started_at < target.started_at);
  const differs = [...earlier]
    .reverse()
    .find((b) => b.input_fingerprint !== target.input_fingerprint);
  return differs ?? earlier[earlier.length - 1] ?? target;
}

export default function EvalsPage() {
  const { index, batches, activeBatch, tasksById } = useSnapshot();
  const [params, setParams] = useSearchParams();
  const b = batches.find((x) => x.name === params.get('b')) ?? activeBatch;
  const a = batches.find((x) => x.name === params.get('a')) ?? defaultBaseline(batches, b);

  const aRuns = useMemo(() => latestRuns(index.runs, a.name), [index.runs, a.name]);
  const bRuns = useMemo(() => latestRuns(index.runs, b.name), [index.runs, b.name]);
  const flips = useMemo(
    () => computeFlips(index.runs, a.name, b.name),
    [index.runs, a.name, b.name],
  );

  const bars = (
    keys: readonly string[],
    keyOf: (r: (typeof aRuns)[number]) => string,
  ): BarDatum[] => {
    const ra = rateBy(aRuns, keys, keyOf);
    const rb = rateBy(bRuns, keys, keyOf);
    return keys.map((name, i) => ({
      name,
      a: (ra[i]?.rate ?? 0) * 100,
      b: (rb[i]?.rate ?? 0) * 100,
      aNote: `${String(ra[i]?.passed ?? 0)} of ${String(ra[i]?.total ?? 0)}`,
      bNote: `${String(rb[i]?.passed ?? 0)} of ${String(rb[i]?.total ?? 0)}`,
    }));
  };
  const pct = (n: number) => formatPct(n / 100, 0);
  const sameConfig = a.name !== b.name && a.input_fingerprint === b.input_fingerprint;

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-[24px] leading-tight font-semibold tracking-tight">Evals</h1>
        <p className="mt-1 max-w-2xl text-muted">
          Compare two batches: pass rate by split and tier, how runs ended, and every task whose
          outcome changed.
        </p>
      </div>

      <BatchPicker
        batches={[...batches].reverse()}
        a={a.name}
        b={b.name}
        onChange={(key, name) => {
          const next = new URLSearchParams(params);
          next.set(key, name);
          if (!next.has('a')) next.set('a', a.name);
          if (!next.has('b')) next.set('b', b.name);
          setParams(next, { replace: true });
        }}
      />

      <div className="grid grid-cols-12 gap-5">
        <div className="col-span-12 lg:col-span-6">
          <GroupedBars
            title="Pass rate by split"
            data={bars(SPLITS, (r) => r.split)}
            aLabel={a.name}
            bLabel={b.name}
            format={pct}
            max={100}
          />
        </div>
        <div className="col-span-12 lg:col-span-6">
          <GroupedBars
            title="Pass rate by tier"
            data={bars(TIERS, (r) => r.tier)}
            aLabel={a.name}
            bLabel={b.name}
            format={pct}
            max={100}
          />
        </div>
        <div className="col-span-12 lg:col-span-5">
          <OutcomeCompare a={a.name} b={b.name} aRuns={aRuns} bRuns={bRuns} />
        </div>
        <div className="col-span-12 lg:col-span-7">
          <DatasetMatrix datasets={index.datasets} batches={batches} runs={index.runs} />
        </div>
      </div>

      <FlipTable
        flips={flips}
        tasksById={tasksById}
        a={a.name}
        b={b.name}
        sameConfig={sameConfig}
      />
    </div>
  );
}
