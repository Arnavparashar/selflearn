import type { LucideIcon } from 'lucide-react';
import { TrendingDown, TrendingUp } from 'lucide-react';
import type { ReactNode } from 'react';
import { Sparkline } from './Sparkline';

export interface Delta {
  /** Text such as "+10.0 pts". */
  label: string;
  /** Direction of the change. It sets the arrow. */
  direction: 'up' | 'down' | 'flat';
  /** Whether the change is good (true), bad (false) or neither (null). It sets the colour. */
  good: boolean | null;
}

interface Props {
  icon: LucideIcon;
  label: string;
  value: ReactNode;
  sub: string;
  delta?: Delta | undefined;
  spark?: readonly number[];
  primary?: boolean;
}

function DeltaChip({ delta }: { delta: Delta }) {
  const Arrow = delta.direction === 'down' ? TrendingDown : TrendingUp;
  const tone =
    delta.good === null
      ? 'bg-surface-3 text-muted'
      : delta.good
        ? 'bg-passed/15 text-passed'
        : 'bg-submit-sql-error/15 text-submit-sql-error';
  return (
    <span
      className={`mono inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] ${tone}`}
    >
      {delta.direction === 'flat' ? null : <Arrow size={12} aria-hidden />}
      {delta.label}
    </span>
  );
}

/** One headline metric. The primary tile uses a violet-to-indigo fill with a bar texture. */
export function KpiTile({ icon: Icon, label, value, sub, delta, spark, primary = false }: Props) {
  return (
    <div
      className={`relative flex min-h-[136px] flex-col justify-between gap-4 overflow-hidden rounded-[16px] border p-4 ${
        primary ? 'border-accent/40 text-white' : 'card'
      }`}
      style={
        primary
          ? {
              background: 'linear-gradient(135deg, var(--accent) 0%, var(--accent-deep) 100%)',
              boxShadow: '0 0 40px -10px var(--accent), inset 0 1px 0 rgb(255 255 255 / 0.18)',
            }
          : undefined
      }
    >
      {primary ? (
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-30"
          style={{
            backgroundImage:
              'repeating-linear-gradient(90deg, rgb(255 255 255 / 0.16) 0 2px, transparent 2px 9px)',
            maskImage: 'linear-gradient(180deg, transparent 20%, black 100%)',
          }}
        />
      ) : null}
      <div className="relative flex items-start justify-between gap-2">
        <div
          className={`flex items-center gap-2 text-xs ${primary ? 'text-white/85' : 'text-muted'}`}
        >
          <Icon size={15} aria-hidden />
          <span>{label}</span>
        </div>
        {delta ? <DeltaChip delta={delta} /> : null}
      </div>
      <div className="relative">
        <div className="tnum text-[36px] leading-none font-semibold tracking-tight whitespace-nowrap">
          {value}
        </div>
        <div className={`mt-2 max-w-[62%] text-xs ${primary ? 'text-white/80' : 'text-muted'}`}>
          {sub}
        </div>
        {spark ? (
          <Sparkline
            values={spark}
            width={78}
            height={34}
            color={primary ? 'rgb(255 255 255 / 0.9)' : 'var(--cyan)'}
            className="absolute right-0 bottom-0"
          />
        ) : null}
      </div>
    </div>
  );
}
