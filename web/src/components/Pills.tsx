import type { ReactNode } from 'react';
import { outcomeMeta } from '../lib/outcomes';

/** A small status dot. `glow` adds a soft halo (use it only for live status). */
export function Dot({ color, glow = false }: { color: string; glow?: boolean }) {
  return (
    <span
      aria-hidden
      className="inline-block size-1.5 shrink-0 rounded-full"
      style={{ background: color, boxShadow: glow ? `0 0 8px 1px ${color}` : undefined }}
    />
  );
}

/** A neutral rounded chip for metadata such as dataset, tier or split. */
export function Chip({
  children,
  tone = 'neutral',
  mono = false,
  title,
}: {
  children: ReactNode;
  tone?: 'neutral' | 'accent' | 'cyan' | 'orange';
  mono?: boolean;
  title?: string;
}) {
  const tones = {
    neutral: 'border-line bg-surface-2 text-muted',
    accent: 'border-accent/30 bg-accent/12 text-accent-text',
    cyan: 'border-cyan/25 bg-cyan/10 text-cyan',
    orange: 'border-orange/30 bg-orange/12 text-orange',
  };
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs whitespace-nowrap ${tones[tone]} ${mono ? 'mono' : ''}`}
    >
      {children}
    </span>
  );
}

/** The outcome of a run as a coloured pill. */
export function OutcomePill({ outcome }: { outcome: string }) {
  const meta = outcomeMeta(outcome);
  return (
    <span
      title={meta.hint}
      className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap"
      style={{
        color: meta.color,
        background: `color-mix(in srgb, ${meta.color} 13%, transparent)`,
        boxShadow: `inset 0 0 0 1px color-mix(in srgb, ${meta.color} 28%, transparent)`,
      }}
    >
      <Dot color={meta.color} />
      {meta.label}
    </span>
  );
}

/** A tiny horizontal bar for a 0 to 1 score. */
export function ScoreBar({ value, color = 'var(--accent)' }: { value: number; color?: string }) {
  const pct = Math.round(Math.min(1, Math.max(0, value)) * 100);
  return (
    <span className="flex items-center gap-2" title={`${String(pct)}%`}>
      <span className="h-1.5 w-9 overflow-hidden rounded-full bg-surface-3" aria-hidden>
        <span
          className="block h-full rounded-full"
          style={{ width: `${String(pct)}%`, background: color }}
        />
      </span>
      <span className="mono tnum w-8 text-xs text-muted">{value.toFixed(2)}</span>
    </span>
  );
}
