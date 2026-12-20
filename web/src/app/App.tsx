import { lazy } from 'react';
import { HashRouter, Route, Routes } from 'react-router-dom';
import { OverviewPage } from '../features/overview/OverviewPage';
import { Shell } from './Shell';
import { SnapshotProvider } from './SnapshotProvider';
import type { Index } from '../schema/snapshot';

// Overview is the landing screen, so it ships in the main bundle; the others load on demand.
const RunsPage = lazy(() => import('../features/runs/RunsPage'));
const TracePage = lazy(() => import('../features/trace/TracePage'));
const EvalsPage = lazy(() => import('../features/evals/EvalsPage'));
const DatasetsPage = lazy(() => import('../features/datasets/DatasetsPage'));

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<OverviewPage />} />
        <Route path="runs" element={<RunsPage />} />
        <Route path="runs/:runId" element={<TracePage />} />
        <Route path="evals" element={<EvalsPage />} />
        <Route path="datasets" element={<DatasetsPage />} />
        <Route path="*" element={<OverviewPage />} />
      </Route>
    </Routes>
  );
}

/** The whole app. `preloaded` lets tests skip the network. */
export function App({ preloaded }: { preloaded?: Index }) {
  return (
    <SnapshotProvider {...(preloaded ? { preloaded } : {})}>
      <HashRouter>
        <AppRoutes />
      </HashRouter>
    </SnapshotProvider>
  );
}
