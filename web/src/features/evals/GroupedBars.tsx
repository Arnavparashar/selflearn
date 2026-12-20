import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

export interface BarDatum {
  name: string;
  a: number;
  b: number;
  /** Optional detail for the tooltip, such as "4 of 9". */
  aNote?: string;
  bNote?: string;
}

interface Props {
  title: string;
  data: BarDatum[];
  aLabel: string;
  bLabel: string;
  /** Format a value for the axis and tooltip. */
  format: (n: number) => string;
  max: number;
}

const AXIS = { fill: 'var(--muted)', fontSize: 11, fontFamily: 'var(--font-mono)' } as const;

interface TipProps {
  active?: boolean;
  label?: string | number;
  payload?: { dataKey?: string | number; value?: number; payload?: BarDatum }[];
  aLabel: string;
  bLabel: string;
  format: (n: number) => string;
}

function Tip({ active, label, payload, aLabel, bLabel, format }: TipProps) {
  if (!active || !payload?.length) return null;
  const datum = payload[0]?.payload;
  if (!datum) return null;
  return (
    <div className="card mono min-w-40 p-3 text-[11.5px] shadow-xl">
      <div className="mb-1.5 text-ink">{String(label)}</div>
      {(
        [
          [aLabel, datum.a, datum.aNote, 'var(--cyan)'],
          [bLabel, datum.b, datum.bNote, 'var(--accent)'],
        ] as const
      ).map(([name, value, note, color]) => (
        <div key={name} className="flex items-center gap-2 text-muted">
          <span aria-hidden className="size-2 rounded-[3px]" style={{ background: color }} />
          <span className="flex-1">{name}</span>
          <span className="text-ink">{format(value)}</span>
          {note ? <span>{note}</span> : null}
        </div>
      ))}
    </div>
  );
}

/** Two bars per group, one per batch. Styled from the design tokens, not the chart defaults. */
export function GroupedBars({ title, data, aLabel, bLabel, format, max }: Props) {
  const summary = data
    .map((d) => `${d.name}: ${aLabel} ${format(d.a)}, ${bLabel} ${format(d.b)}`)
    .join('; ');
  return (
    <figure className="card flex flex-col p-5" aria-label={`${title}. ${summary}`}>
      <figcaption className="mb-4 flex items-center justify-between text-sm font-medium">
        {title}
        <span className="flex gap-3 text-xs font-normal text-muted">
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="size-2 rounded-[3px] bg-cyan" />
            {aLabel}
          </span>
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="size-2 rounded-[3px] bg-accent" />
            {bLabel}
          </span>
        </span>
      </figcaption>
      <div className="h-56" aria-hidden>
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <BarChart
            accessibilityLayer={false}
            data={data}
            margin={{ top: 6, right: 4, bottom: 0, left: 0 }}
            barGap={4}
          >
            <CartesianGrid stroke="var(--border)" vertical={false} strokeDasharray="2 5" />
            <XAxis
              dataKey="name"
              tick={AXIS}
              tickLine={false}
              axisLine={{ stroke: 'var(--border)' }}
            />
            <YAxis
              domain={[0, max]}
              tick={AXIS}
              tickLine={false}
              axisLine={false}
              tickFormatter={format}
              width={44}
              tickCount={5}
            />
            <Tooltip
              cursor={{ fill: 'rgb(255 255 255 / 0.04)' }}
              content={<Tip aLabel={aLabel} bLabel={bLabel} format={format} />}
            />
            <Bar
              dataKey="a"
              fill="var(--cyan)"
              radius={[6, 6, 0, 0]}
              maxBarSize={30}
              isAnimationActive={false}
            />
            <Bar
              dataKey="b"
              fill="var(--accent)"
              radius={[6, 6, 0, 0]}
              maxBarSize={30}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
