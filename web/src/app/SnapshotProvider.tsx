import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { loadIndex, SnapshotError } from '../lib/data';
import { sortedBatches } from '../lib/stats';
import type { Index } from '../schema/snapshot';
import { ErrorScreen } from './ErrorScreen';
import { LoadingScreen } from './LoadingScreen';
import { SnapshotContext, type SnapshotValue } from './snapshotContext';

const STORAGE_KEY = 'huntloop.activeBatch';

function readStored(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStored(name: string): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, name);
  } catch {
    // Storage can be blocked (private windows); the choice then lasts for this visit only.
  }
}

type Load =
  | { state: 'loading' }
  | { state: 'error'; error: SnapshotError }
  | { state: 'ready'; index: Index };

function Ready({ index, children }: { index: Index; children: ReactNode }) {
  const batches = useMemo(() => sortedBatches(index.batches), [index.batches]);
  const [chosen, setChosen] = useState<string | null>(readStored);
  const latest = batches[batches.length - 1];
  const activeBatch = batches.find((b) => b.name === chosen) ?? latest;

  const value = useMemo<SnapshotValue | null>(() => {
    if (!activeBatch) return null;
    return {
      index,
      batches,
      activeBatch,
      setActiveBatch: (name: string) => {
        setChosen(name);
        writeStored(name);
      },
      tasksById: new Map(index.tasks.map((t) => [t.task_id, t])),
      runsById: new Map(index.runs.map((r) => [r.run_id, r])),
    };
  }, [index, batches, activeBatch]);

  if (!value) {
    return (
      <ErrorScreen
        title="The snapshot has no batches"
        message="Run the agent with `python -m huntloop run`, then export the snapshot again."
      />
    );
  }
  return <SnapshotContext.Provider value={value}>{children}</SnapshotContext.Provider>;
}

/** Loads and validates `data/index.json`, then provides it to the app. */
export function SnapshotProvider({
  children,
  preloaded,
}: {
  children: ReactNode;
  preloaded?: Index;
}) {
  const [load, setLoad] = useState<Load>(
    preloaded ? { state: 'ready', index: preloaded } : { state: 'loading' },
  );

  useEffect(() => {
    if (preloaded) return;
    let cancelled = false;
    loadIndex().then(
      (index) => {
        if (!cancelled) setLoad({ state: 'ready', index });
      },
      (error: unknown) => {
        const err =
          error instanceof SnapshotError
            ? error
            : new SnapshotError('network', 'The snapshot could not be loaded.', String(error));
        if (!cancelled) setLoad({ state: 'error', error: err });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [preloaded]);

  if (load.state === 'loading') return <LoadingScreen />;
  if (load.state === 'error') {
    const titles = {
      network: 'The snapshot could not be loaded',
      version: 'The snapshot is a different version',
      schema: 'The snapshot is not in the expected shape',
    };
    return (
      <ErrorScreen
        title={titles[load.error.kind]}
        message={load.error.message}
        detail={load.error.detail}
      />
    );
  }
  return <Ready index={load.index}>{children}</Ready>;
}
