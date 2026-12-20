import { NavLink } from 'react-router-dom';
import { Dot } from '../components/Pills';
import { formatPct, formatTime } from '../lib/format';
import { latestRuns } from '../lib/stats';
import { NAV } from './nav';
import { useSnapshot } from './snapshotContext';

/** The wider section menu: screens with counts, the batches, and harness status. */
export function SectionNav({ onNavigate }: { onNavigate?: () => void }) {
  const { index, batches, activeBatch, setActiveBatch } = useSnapshot();
  const counts: Record<string, number | undefined> = {
    '/runs': latestRuns(index.runs).length,
    '/datasets': index.datasets.length,
    '/evals': batches.length,
  };
  const built = index.harness.filter((s) => s.status === 'built').length;
  const planned = index.harness.length - built;

  return (
    <div className="flex h-full flex-col gap-6 p-4">
      <div>
        <div className="text-[15px] font-semibold tracking-tight">HuntLoop</div>
        <div className="mt-0.5 text-xs text-muted">Snapshot {formatTime(index.generated_at)}</div>
      </div>

      <ul className="flex flex-col gap-0.5">
        {NAV.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              end={item.end}
              onClick={onNavigate}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] transition-colors duration-150 ${
                  isActive
                    ? 'bg-surface-3 text-ink'
                    : 'text-muted hover:bg-surface-2 hover:text-ink'
                }`
              }
            >
              <item.icon size={16} aria-hidden />
              <span className="flex-1">{item.label}</span>
              {counts[item.to] !== undefined ? (
                <span className="mono tnum text-xs text-muted">{counts[item.to]}</span>
              ) : null}
            </NavLink>
          </li>
        ))}
      </ul>

      <section aria-labelledby="batches-heading">
        <h2 id="batches-heading" className="eyebrow mb-2 px-2.5">
          Batches
        </h2>
        <ul className="flex flex-col gap-0.5">
          {[...batches].reverse().map((b) => {
            const active = b.name === activeBatch.name;
            return (
              <li key={b.name}>
                <button
                  type="button"
                  onClick={() => {
                    setActiveBatch(b.name);
                    onNavigate?.();
                  }}
                  aria-pressed={active}
                  className={`flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] transition-colors duration-150 ${
                    active
                      ? 'bg-surface-3 text-ink'
                      : 'text-muted hover:bg-surface-2 hover:text-ink'
                  }`}
                >
                  <Dot color={active ? 'var(--orange)' : 'var(--subtle)'} glow={active} />
                  <span className="mono flex-1 truncate text-xs">{b.name}</span>
                  <span className="mono tnum text-xs">{formatPct(b.pass_rate, 0)}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </section>

      <div className="mt-auto rounded-xl border border-line bg-raised/60 p-3 text-xs text-muted">
        <div className="mb-1 font-medium text-ink">Harness</div>
        {built} stages built, {planned} planned
      </div>
    </div>
  );
}
