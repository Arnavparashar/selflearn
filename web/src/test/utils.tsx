import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import { AppRoutes } from '../app/App';
import { SnapshotProvider } from '../app/SnapshotProvider';
import type { Index } from '../schema/snapshot';
import { makeIndex, makeRunDetail } from './fixture';

/** Render the whole app at a route with a preloaded snapshot (no network). */
export function renderApp(route = '/', index: Index = makeIndex()) {
  return render(
    <SnapshotProvider preloaded={index}>
      <MemoryRouter initialEntries={[route]}>
        <AppRoutes />
      </MemoryRouter>
    </SnapshotProvider>,
  );
}

/** Answer fetches for `runs/<id>.json` with the fixture run detail, and 404 for anything else. */
export function stubRunFetch(): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn((url: string) => {
    const match = /runs\/(run_[^/]+)\.json$/.exec(url);
    if (!match?.[1]) return Promise.resolve(new Response('not found', { status: 404 }));
    return Promise.resolve(new Response(JSON.stringify(makeRunDetail(match[1]))));
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}
