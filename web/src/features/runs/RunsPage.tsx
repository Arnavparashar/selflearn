import { useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useSnapshot } from '../../app/snapshotContext';
import { OUTCOMES, outcomeMeta } from '../../lib/outcomes';
import { distinct, EMPTY_FILTERS, filterRuns, latestRuns, type RunFilters } from '../../lib/stats';
import { RunFilterBar } from './RunFilters';
import { RunsTable } from './RunsTable';

const KEYS = Object.keys(EMPTY_FILTERS) as (keyof RunFilters)[];

/** Read the filters from the URL. With no batch in the URL, the active batch is used. */
export function readFilters(params: URLSearchParams, activeBatch: string): RunFilters {
  const f = { ...EMPTY_FILTERS };
  for (const key of KEYS) f[key] = params.get(key) ?? '';
  if (f.batch === '') f.batch = activeBatch;
  return f;
}

export default function RunsPage() {
  const { index, activeBatch } = useSnapshot();
  const [params, setParams] = useSearchParams();
  const filters = readFilters(params, activeBatch.name);

  const all = useMemo(() => latestRuns(index.runs), [index.runs]);
  const shown = useMemo(() => filterRuns(all, filters), [all, filters]);

  const setFilter = (key: keyof RunFilters, value: string) => {
    const next = new URLSearchParams(params);
    if (value === '') next.delete(key);
    else next.set(key, value);
    setParams(next, { replace: true });
  };

  const isDefault = KEYS.every((k) =>
    k === 'batch' ? filters.batch === activeBatch.name : filters[k] === '',
  );

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-[24px] leading-tight font-semibold tracking-tight">Runs</h1>
        <p className="mt-1 max-w-2xl text-muted">
          Every finished run. Pick one to see each step the agent took and how its answer compares
          with the gold result.
        </p>
      </div>
      <section aria-label="Runs" className="card overflow-hidden">
        <RunFilterBar
          filters={filters}
          batches={index.batches.map((b) => b.name).reverse()}
          datasets={distinct(all, (r) => r.dataset)}
          tactics={distinct(all, (r) => r.tactic)}
          outcomes={OUTCOMES.map((o) => ({ value: o, label: outcomeMeta(o).label }))}
          shown={shown.length}
          total={
            filters.batch === 'all'
              ? all.length
              : all.filter((r) => r.batch === filters.batch).length
          }
          isDefault={isDefault}
          onChange={setFilter}
          onClear={() => {
            setParams(new URLSearchParams(), { replace: true });
          }}
        />
        <RunsTable runs={shown} showBatch={filters.batch === 'all'} />
      </section>
    </div>
  );
}
