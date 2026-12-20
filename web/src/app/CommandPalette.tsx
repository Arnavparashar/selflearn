import { CornerDownLeft, Search } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Dot } from '../components/Pills';
import { outcomeMeta } from '../lib/outcomes';
import { NAV } from './nav';
import { useSnapshot } from './snapshotContext';

interface Entry {
  id: string;
  group: 'Screens' | 'Tasks' | 'Runs';
  label: string;
  hint: string;
  to: string;
  dot?: string;
}

const LIMIT = 8;

/** The ⌘K / Ctrl+K palette: jump to a screen, a task or a run. */
export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  return open ? <PaletteDialog onClose={onClose} /> : null;
}

/** Mounted only while open, so its query and cursor start fresh every time. */
function PaletteDialog({ onClose }: { onClose: () => void }) {
  const { index, activeBatch } = useSnapshot();
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [cursor, setCursor] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const entries = useMemo<Entry[]>(() => {
    const screens = NAV.map<Entry>((n) => ({
      id: `screen:${n.to}`,
      group: 'Screens',
      label: n.label,
      hint: 'Screen',
      to: n.to,
    }));
    const tasks = index.tasks.map<Entry>((t) => ({
      id: `task:${t.task_id}`,
      group: 'Tasks',
      label: t.task_id,
      hint: t.question,
      to: `/runs?batch=all&q=${encodeURIComponent(t.task_id)}`,
    }));
    const runs = index.runs
      .filter((r) => r.is_latest && r.batch === activeBatch.name)
      .map<Entry>((r) => ({
        id: `run:${r.run_id}`,
        group: 'Runs',
        label: r.run_id,
        hint: `${r.task_id} · ${outcomeMeta(r.outcome).label}`,
        to: `/runs/${r.run_id}`,
        dot: outcomeMeta(r.outcome).color,
      }));
    return [...screens, ...tasks, ...runs];
  }, [index, activeBatch.name]);

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    const match = (e: Entry) => q === '' || `${e.label} ${e.hint}`.toLowerCase().includes(q);
    const out: Entry[] = [];
    for (const group of ['Screens', 'Tasks', 'Runs'] as const) {
      out.push(...entries.filter((e) => e.group === group && match(e)).slice(0, LIMIT));
    }
    return out;
  }, [entries, query]);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const go = (entry: Entry | undefined) => {
    if (!entry) return;
    onClose();
    void navigate(entry.to);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setCursor((c) => Math.min(results.length - 1, c + 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setCursor((c) => Math.max(0, c - 1));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      go(results[cursor]);
    }
  };

  let lastGroup = '';
  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center px-4 pt-[14vh]"
      style={{ animation: 'fade-in 150ms ease-out' }}
    >
      <button
        type="button"
        tabIndex={-1}
        aria-label="Close the search"
        className="absolute inset-0 cursor-default bg-bg/70 backdrop-blur-sm"
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Command palette"
        className="card relative w-full max-w-xl overflow-hidden shadow-2xl"
      >
        <div className="flex items-center gap-3 border-b border-line px-4">
          <Search size={16} className="text-muted" aria-hidden />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setCursor(0);
            }}
            onKeyDown={onKeyDown}
            placeholder="Jump to a run, task or screen"
            aria-label="Search"
            role="combobox"
            aria-expanded
            aria-controls="palette-results"
            className="h-12 flex-1 bg-transparent text-[14px] text-ink outline-none placeholder:text-muted"
          />
          <kbd className="mono rounded-md border border-line bg-surface-2 px-1.5 py-0.5 text-[10.5px] text-muted">
            Esc
          </kbd>
        </div>
        <ul id="palette-results" role="listbox" className="max-h-[50vh] overflow-y-auto p-2">
          {results.length === 0 ? (
            <li className="px-3 py-8 text-center text-muted">No match. Try a task id or run id.</li>
          ) : null}
          {results.map((e, i) => {
            const header = e.group !== lastGroup;
            lastGroup = e.group;
            return (
              <li key={e.id} role="presentation">
                {header ? <div className="eyebrow px-3 pt-2 pb-1">{e.group}</div> : null}
                <button
                  type="button"
                  role="option"
                  aria-selected={i === cursor}
                  onMouseMove={() => {
                    setCursor(i);
                  }}
                  onClick={() => {
                    go(e);
                  }}
                  className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[13px] ${
                    i === cursor ? 'bg-accent/16 text-ink' : 'text-muted'
                  }`}
                >
                  {e.dot ? <Dot color={e.dot} /> : null}
                  <span className="mono shrink-0 text-ink">{e.label}</span>
                  <span className="min-w-0 flex-1 truncate">{e.hint}</span>
                  {i === cursor ? <CornerDownLeft size={14} aria-hidden /> : null}
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}
