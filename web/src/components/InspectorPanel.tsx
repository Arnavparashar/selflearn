import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import { useState } from 'react';

export interface InspectorTab {
  id: string;
  label: string;
  icon: LucideIcon;
  content: ReactNode;
}

interface Props {
  eyebrow?: string;
  title: string;
  subtitle?: ReactNode;
  badge?: ReactNode;
  /** Exactly three mini stats, shown in a 3-column grid. */
  stats: { label: string; value: ReactNode }[];
  chips?: ReactNode;
  tabs?: InspectorTab[];
  /** A mono block labelled "Last output". */
  output?: { label?: string; text: string };
  children?: ReactNode;
  className?: string;
}

/**
 * The right-hand inspector: a heading, a row of icon tabs, a three-column stat grid, chips and a
 * mono output block. Every screen uses it for whatever is selected.
 */
export function InspectorPanel({
  eyebrow,
  title,
  subtitle,
  badge,
  stats,
  chips,
  tabs,
  output,
  children,
  className = '',
}: Props) {
  const [active, setActive] = useState(0);
  const tab = tabs?.[active];
  return (
    <aside
      aria-label={`${title} inspector`}
      className={`card flex min-w-0 flex-col gap-4 p-5 ${className}`}
      style={{ animation: 'slide-in 200ms ease-out' }}
    >
      <header>
        {eyebrow ? <div className="eyebrow mb-1.5">{eyebrow}</div> : null}
        <div className="flex items-start justify-between gap-3">
          <h2 className="text-lg leading-snug font-semibold tracking-tight">{title}</h2>
          {badge}
        </div>
        {subtitle ? <div className="mt-1 text-xs text-muted">{subtitle}</div> : null}
      </header>

      {tabs && tabs.length > 1 ? (
        <div role="tablist" aria-label="Inspector sections" className="flex gap-1">
          {tabs.map((t, i) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={i === active}
              aria-label={t.label}
              title={t.label}
              onClick={() => {
                setActive(i);
              }}
              className={`flex size-8 items-center justify-center rounded-lg transition-colors duration-150 ${
                i === active
                  ? 'bg-accent/18 text-accent-text'
                  : 'text-muted hover:bg-surface-3 hover:text-ink'
              }`}
            >
              <t.icon size={16} aria-hidden />
            </button>
          ))}
        </div>
      ) : null}

      <dl className="grid grid-cols-3 gap-2">
        {stats.map((s) => (
          <div
            key={s.label}
            className="min-w-0 rounded-xl border border-line bg-raised/60 px-3 py-2.5"
          >
            <dt className="eyebrow !text-[10px]">{s.label}</dt>
            <dd
              className="mono tnum mt-1 truncate text-[13px] text-ink"
              title={typeof s.value === 'string' ? s.value : undefined}
            >
              {s.value}
            </dd>
          </div>
        ))}
      </dl>

      {chips ? <div className="flex flex-wrap gap-1.5">{chips}</div> : null}
      {tab ? <div role="tabpanel">{tab.content}</div> : null}
      {children}
      {output ? (
        <div>
          <div className="eyebrow mb-1.5">{output.label ?? 'Last output'}</div>
          <pre
            tabIndex={0}
            role="group"
            aria-label={output.label ?? 'Last output'}
            className="mono max-h-44 overflow-auto rounded-xl border border-line bg-raised p-3 text-[11.5px] leading-relaxed whitespace-pre-wrap text-muted"
          >
            {output.text}
          </pre>
        </div>
      ) : null}
    </aside>
  );
}
