import { ChevronRight, Menu, Search } from 'lucide-react';
import { useLocation, useSearchParams } from 'react-router-dom';
import { Dot } from '../components/Pills';
import { formatInt } from '../lib/format';
import { NAV } from './nav';
import { useSnapshot } from './snapshotContext';

function useCrumbs(): string[] {
  const { pathname } = useLocation();
  const [params] = useSearchParams();
  const { runsById } = useSnapshot();
  const section = NAV.find((n) => (n.end ? pathname === n.to : pathname.startsWith(n.to)));
  const crumbs = ['HuntLoop', section?.label ?? 'Overview'];
  const runMatch = /^\/runs\/([^/]+)/.exec(pathname);
  const runId = runMatch?.[1];
  if (runId) {
    const run = runsById.get(decodeURIComponent(runId));
    if (run) crumbs[1] = run.dataset;
    crumbs.push('Trace');
  } else if (pathname === '/runs' && params.get('dataset')) {
    crumbs[1] = params.get('dataset') ?? 'Runs';
  }
  return crumbs;
}

interface Props {
  onOpenPalette: () => void;
  onOpenMenu: () => void;
}

/** The slim top bar: breadcrumb, search, and the active batch and model chips. */
export function TopBar({ onOpenPalette, onOpenMenu }: Props) {
  const { index, batches, activeBatch, setActiveBatch } = useSnapshot();
  const crumbs = useCrumbs();
  const isMac = typeof navigator !== 'undefined' && /mac/i.test(navigator.platform);
  const finished = index.runs.filter((r) => r.is_latest).length;

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-bg/80 px-4 backdrop-blur md:px-5">
      <button
        type="button"
        onClick={onOpenMenu}
        aria-label="Open the menu"
        className="flex size-9 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-ink md:hidden"
      >
        <Menu size={18} aria-hidden />
      </button>

      <nav
        aria-label="Breadcrumb"
        className="hidden min-w-0 items-center gap-1.5 text-[13px] sm:flex"
      >
        {crumbs.map((c, i) => (
          <span key={`${c}-${String(i)}`} className="flex min-w-0 items-center gap-1.5">
            {i > 0 ? <ChevronRight size={13} className="text-subtle" aria-hidden /> : null}
            <span
              className={`truncate ${i === crumbs.length - 1 ? 'font-medium text-ink' : 'text-muted'}`}
              aria-current={i === crumbs.length - 1 ? 'page' : undefined}
            >
              {c}
            </span>
          </span>
        ))}
      </nav>

      <div className="flex flex-1 justify-center">
        <button
          type="button"
          onClick={onOpenPalette}
          aria-label="Search runs, tasks and screens"
          className="flex h-9 w-full max-w-[420px] items-center gap-2.5 rounded-xl border border-line bg-surface px-3 text-[13px] text-muted transition-colors duration-150 hover:border-line-strong hover:text-ink"
        >
          <Search size={15} aria-hidden />
          <span className="flex-1 truncate text-left">Search runs, tasks, screens</span>
          <kbd className="mono rounded-md border border-line bg-surface-2 px-1.5 py-0.5 text-[10.5px]">
            {isMac ? '⌘K' : 'Ctrl K'}
          </kbd>
        </button>
      </div>

      <div className="flex items-center gap-2">
        <label className="relative hidden items-center sm:flex">
          <span className="sr-only">Active batch</span>
          <span className="pointer-events-none absolute left-3">
            <Dot color="var(--orange)" glow />
          </span>
          <select
            value={activeBatch.name}
            onChange={(e) => {
              setActiveBatch(e.target.value);
            }}
            className="mono h-8 cursor-pointer appearance-none rounded-full border border-orange/30 bg-orange/10 pr-3 pl-7 text-xs text-ink hover:border-orange/50"
          >
            {[...batches].reverse().map((b) => (
              <option key={b.name} value={b.name}>
                {b.name}
              </option>
            ))}
          </select>
        </label>
        <span className="mono hidden h-8 items-center gap-2 rounded-full border border-line bg-surface px-3 text-xs text-muted lg:inline-flex">
          <Dot color="var(--passed)" glow />
          {index.models.actor}
        </span>
        <span className="mono tnum hidden h-8 items-center rounded-full border border-line bg-surface px-3 text-xs text-muted xl:inline-flex">
          {formatInt(finished)} runs
        </span>
      </div>
    </header>
  );
}
