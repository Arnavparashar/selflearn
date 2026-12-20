import { useEffect, useState } from 'react';
import type { RunDetail } from '../schema/snapshot';
import { loadRun, SnapshotError } from './data';

export type RunDetailState =
  | { status: 'loading' }
  | { status: 'error'; error: SnapshotError }
  | { status: 'ready'; run: RunDetail };

/** Load one run file when the id changes. Files are cached, so revisiting a run is instant. */
export function useRunDetail(runId: string): RunDetailState {
  const [state, setState] = useState<{ id: string; value: RunDetailState } | null>(null);

  useEffect(() => {
    let cancelled = false;
    loadRun(runId).then(
      (run) => {
        if (!cancelled) setState({ id: runId, value: { status: 'ready', run } });
      },
      (error: unknown) => {
        const err =
          error instanceof SnapshotError
            ? error
            : new SnapshotError('network', 'The run could not be loaded.', String(error));
        if (!cancelled) setState({ id: runId, value: { status: 'error', error: err } });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [runId]);

  // A result for an earlier run id is stale: show the loading state until the new one arrives.
  return state !== null && state.id === runId ? state.value : { status: 'loading' };
}
