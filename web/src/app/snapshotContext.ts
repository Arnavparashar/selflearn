import { createContext, useContext } from 'react';
import type { Batch, Index, RunSummary, Task } from '../schema/snapshot';

export interface SnapshotValue {
  index: Index;
  /** Batches in start order. */
  batches: Batch[];
  /** The batch the overview, KPIs and default filters use. */
  activeBatch: Batch;
  setActiveBatch: (name: string) => void;
  tasksById: Map<string, Task>;
  runsById: Map<string, RunSummary>;
}

export const SnapshotContext = createContext<SnapshotValue | null>(null);

export function useSnapshot(): SnapshotValue {
  const value = useContext(SnapshotContext);
  if (value === null) throw new Error('useSnapshot must be used inside <SnapshotProvider>');
  return value;
}
