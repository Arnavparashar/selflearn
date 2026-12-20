import { Fragment } from 'react';

export type RowTone = 'matched' | 'extra' | 'missing' | 'none';

const TONES: Record<RowTone, string> = {
  none: '',
  matched: 'bg-passed/8',
  extra: 'bg-wrong-result/10',
  missing: 'bg-submit-sql-error/10',
};

const MARKS: Record<RowTone, string> = {
  none: '',
  matched: 'bg-passed',
  extra: 'bg-wrong-result',
  missing: 'bg-submit-sql-error',
};

function show(value: unknown): string {
  if (value === null || value === undefined) return 'NULL';
  if (typeof value === 'string') return value;
  return JSON.stringify(value);
}

interface Props {
  columns: readonly string[];
  rows: readonly (readonly unknown[])[];
  tones?: readonly RowTone[];
  caption?: string;
  className?: string;
}

/** A compact table of query results. `tones` tints rows (matched, extra, missing). */
export function ResultTable({ columns, rows, tones, caption, className = '' }: Props) {
  const width = Math.max(columns.length, ...rows.map((r) => r.length), 1);
  const heads = Array.from({ length: width }, (_, i) => columns[i] ?? `col ${String(i + 1)}`);
  return (
    <div
      tabIndex={0}
      role="region"
      aria-label={caption ?? 'Query result'}
      className={`overflow-x-auto rounded-xl border border-line bg-raised ${className}`}
    >
      <table className="mono w-full border-collapse text-[11.5px]">
        {caption ? <caption className="sr-only">{caption}</caption> : null}
        <thead>
          <tr className="border-b border-line text-left text-muted">
            {tones ? <th className="w-1.5 p-0" aria-hidden /> : null}
            {heads.map((h, i) => (
              <th key={i} scope="col" className="px-3 py-1.5 font-medium whitespace-nowrap">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => {
            const tone = tones?.[r] ?? 'none';
            return (
              <tr key={r} className={`border-b border-line/60 last:border-0 ${TONES[tone]}`}>
                {tones ? (
                  <td className="w-1.5 p-0" title={tone}>
                    <span className={`block h-full min-h-6 w-[3px] ${MARKS[tone]}`} aria-hidden />
                  </td>
                ) : null}
                {heads.map((_, c) => (
                  <Fragment key={c}>
                    <td
                      className="max-w-[360px] truncate px-3 py-1.5 whitespace-nowrap text-ink/90"
                      title={show(row[c])}
                    >
                      {show(row[c])}
                    </td>
                  </Fragment>
                ))}
              </tr>
            );
          })}
          {rows.length === 0 ? (
            <tr>
              <td colSpan={heads.length + 1} className="px-3 py-3 text-center text-muted">
                No rows
              </td>
            </tr>
          ) : null}
        </tbody>
      </table>
    </div>
  );
}
