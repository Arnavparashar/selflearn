import { ResultTable, type RowTone } from '../../components/ResultTable';
import { outcomeMeta } from '../../lib/outcomes';
import type { RunDetail } from '../../schema/snapshot';

const MAX_ROWS = 40;

function Legend() {
  const items: [string, string][] = [
    ['var(--passed)', 'Matched'],
    ['var(--wrong-result)', 'Extra row'],
    ['var(--submit-sql-error)', 'Missing row'],
  ];
  return (
    <ul className="flex flex-wrap gap-4 text-xs text-muted">
      {items.map(([color, label]) => (
        <li key={label} className="flex items-center gap-1.5">
          <span aria-hidden className="h-3 w-[3px] rounded-full" style={{ background: color }} />
          {label}
        </li>
      ))}
    </ul>
  );
}

/** The submitted result and the gold result side by side, with matched, extra and missing rows tinted. */
export function ResultsCompare({ run }: { run: RunDetail }) {
  const submitted = run.submitted_rows;
  const subTones: RowTone[] = run.submitted_row_status ?? [];
  const meta = outcomeMeta(run.outcome);
  return (
    <section aria-labelledby="compare" className="card flex flex-col gap-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="compare" className="text-sm font-medium">
          Submitted result vs gold result
        </h2>
        <Legend />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="min-w-0">
          <div className="eyebrow mb-2">Submitted by the agent</div>
          {submitted ? (
            <ResultTable
              caption="Rows the agent submitted"
              columns={run.submitted_columns ?? []}
              rows={submitted.slice(0, MAX_ROWS)}
              tones={subTones.slice(0, MAX_ROWS)}
            />
          ) : (
            <p className="rounded-xl border border-line bg-raised p-4 text-[13px] text-muted">
              No result was submitted. The run ended as{' '}
              <span style={{ color: meta.color }}>{meta.label.toLowerCase()}</span>: {meta.hint}
            </p>
          )}
          {submitted && submitted.length > MAX_ROWS ? (
            <p className="mt-2 text-xs text-muted">
              Showing {MAX_ROWS} of {submitted.length} rows.
            </p>
          ) : null}
        </div>
        <div className="min-w-0">
          <div className="eyebrow mb-2">Gold result</div>
          <ResultTable
            caption="Rows of the gold result"
            columns={run.gold_columns}
            rows={run.gold_rows.slice(0, MAX_ROWS)}
            tones={run.gold_row_status.slice(0, MAX_ROWS)}
          />
          {run.gold_rows.length > MAX_ROWS ? (
            <p className="mt-2 text-xs text-muted">
              Showing {MAX_ROWS} of {run.gold_rows.length} rows.
            </p>
          ) : null}
        </div>
      </div>
    </section>
  );
}
