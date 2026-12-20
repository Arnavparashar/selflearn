import { tokenizeSql, type SqlTokenType } from '../lib/sql';

const COLORS: Record<SqlTokenType, string> = {
  keyword: 'text-accent-text',
  string: 'text-passed',
  number: 'text-orange',
  comment: 'text-muted italic',
  function: 'text-cyan',
  identifier: 'text-ink',
  punct: 'text-muted',
  space: '',
};

/** SQL with simple syntax highlighting, in the mono face. */
export function SqlBlock({ sql, className = '' }: { sql: string; className?: string }) {
  return (
    <pre
      tabIndex={0}
      role="group"
      aria-label="SQL"
      className={`mono overflow-x-auto rounded-xl border border-line bg-raised p-3 text-[12.5px] leading-relaxed whitespace-pre-wrap ${className}`}
    >
      <code>
        {tokenizeSql(sql).map((t, i) => (
          <span key={i} className={COLORS[t.type]}>
            {t.text}
          </span>
        ))}
      </code>
    </pre>
  );
}
