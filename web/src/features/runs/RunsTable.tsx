import { useTable } from '@tanstack/react-table';
import { ArrowDown, ArrowUp, ChevronsUpDown } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import type { RunSummary } from '../../schema/snapshot';
import { runColumns, runColumnsWithBatch, runFeatures } from './runsColumns';

/** The sortable runs table. Click a row (or its run id) to open the trace. */
export function RunsTable({ runs, showBatch }: { runs: RunSummary[]; showBatch: boolean }) {
  const navigate = useNavigate();
  const table = useTable({
    features: runFeatures,
    columns: showBatch ? runColumnsWithBatch : runColumns,
    data: runs,
    initialState: { sorting: [{ id: 'run_id', desc: false }] },
  });

  return (
    <div className="max-h-[calc(100vh-290px)] min-h-[260px] overflow-auto rounded-b-[16px]">
      <table className="w-full min-w-[900px] border-separate border-spacing-0 text-left">
        <thead>
          {table.getHeaderGroups().map((group) => (
            <tr key={group.id}>
              {group.headers.map((header) => {
                const sorted = header.column.getIsSorted();
                const Icon =
                  sorted === 'asc' ? ArrowUp : sorted === 'desc' ? ArrowDown : ChevronsUpDown;
                return (
                  <th
                    key={header.id}
                    scope="col"
                    aria-sort={
                      sorted === 'asc' ? 'ascending' : sorted === 'desc' ? 'descending' : 'none'
                    }
                    className="sticky top-0 z-10 border-b border-line bg-surface-2 px-2.5 py-2.5 text-[11px] font-medium tracking-wide text-muted"
                  >
                    <button
                      type="button"
                      onClick={header.column.getToggleSortingHandler()}
                      className="flex items-center gap-1.5 uppercase transition-colors duration-150 hover:text-ink"
                    >
                      <table.FlexRender header={header} />
                      <Icon
                        size={12}
                        aria-hidden
                        className={sorted ? 'text-accent-text' : 'opacity-50'}
                      />
                    </button>
                  </th>
                );
              })}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((row) => (
            <tr
              key={row.id}
              onClick={() => {
                void navigate(`/runs/${row.original.run_id}`);
              }}
              className="cursor-pointer transition-colors duration-150 hover:bg-surface-2"
            >
              {row.getAllCells().map((cell) => (
                <td key={cell.id} className="border-b border-line/60 px-2.5 py-2 whitespace-nowrap">
                  <table.FlexRender cell={cell} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {runs.length === 0 ? (
        <p className="px-4 py-10 text-center text-muted">
          No runs match these filters. Clear a filter to see more.
        </p>
      ) : null}
    </div>
  );
}
