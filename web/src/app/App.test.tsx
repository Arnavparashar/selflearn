import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { makeIndex } from '../test/fixture';
import { renderApp } from '../test/utils';
import { SnapshotProvider } from './SnapshotProvider';

function stubIndexFetch(body: unknown, status = 200) {
  vi.stubGlobal('fetch', () => Promise.resolve(new Response(JSON.stringify(body), { status })));
}

describe('snapshot loading', () => {
  it('shows a loading screen, then the app', async () => {
    stubIndexFetch(makeIndex());
    render(
      <SnapshotProvider>
        <p>loaded</p>
      </SnapshotProvider>,
    );
    expect(screen.getByRole('status', { name: 'Loading the snapshot' })).toBeInTheDocument();
    expect(await screen.findByText('loaded')).toBeInTheDocument();
  });

  it('explains a snapshot with a different schema version', async () => {
    stubIndexFetch({ ...makeIndex(), schema_version: 7 });
    render(<SnapshotProvider>x</SnapshotProvider>);
    expect(await screen.findByText('The snapshot is a different version')).toBeInTheDocument();
    expect(screen.getByText(/schema version 7, but this app reads version 1/)).toBeInTheDocument();
  });

  it('explains a snapshot in the wrong shape and says where', async () => {
    stubIndexFetch({ ...makeIndex(), runs: [{ run_id: 1 }] });
    render(<SnapshotProvider>x</SnapshotProvider>);
    expect(
      await screen.findByText('The snapshot is not in the expected shape'),
    ).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('runs.0');
  });

  it('explains a snapshot that is missing', async () => {
    stubIndexFetch({}, 404);
    render(<SnapshotProvider>x</SnapshotProvider>);
    expect(await screen.findByText('The snapshot could not be loaded')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('export-dashboard');
  });

  it('explains a snapshot with no batches instead of showing an empty app', () => {
    renderApp('/', { ...makeIndex(), batches: [], runs: [] });
    expect(screen.getByText('The snapshot has no batches')).toBeInTheDocument();
  });
});

describe('shell', () => {
  it('has a skip link, the screens and the batches', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    expect(screen.getByRole('link', { name: 'Skip to content' })).toHaveAttribute('href', '#main');
    const screens = screen.getByRole('navigation', { name: 'Screens' });
    for (const name of ['Overview', 'Runs', 'Evals', 'Datasets']) {
      expect(within(screens).getByRole('link', { name })).toBeInTheDocument();
    }
    const menu = screen.getByRole('complementary', { name: 'Section menu' });
    expect(within(menu).getByRole('button', { name: /b2/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('shows no placeholder screens', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    expect(screen.queryByText(/coming soon/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Memory' })).not.toBeInTheDocument();
  });

  it('shows the breadcrumb for a screen and for a run', async () => {
    renderApp('/runs');
    const crumbs = await screen.findByRole('navigation', { name: 'Breadcrumb' });
    expect(within(crumbs).getByText('HuntLoop')).toBeInTheDocument();
    expect(within(crumbs).getByText('Runs')).toHaveAttribute('aria-current', 'page');
  });

  it('collapses and expands the section menu, and remembers it', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    await userEvent.click(screen.getByRole('button', { name: 'Collapse the section menu' }));
    expect(screen.queryByRole('complementary', { name: 'Section menu' })).not.toBeInTheDocument();
    expect(window.localStorage.getItem('huntloop.navOpen')).toBe('0');
    await userEvent.click(screen.getByRole('button', { name: 'Expand the section menu' }));
    expect(screen.getByRole('complementary', { name: 'Section menu' })).toBeInTheDocument();
  });

  it('remembers the active batch', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    await userEvent.selectOptions(screen.getByLabelText('Active batch'), 'b1');
    expect(window.localStorage.getItem('huntloop.activeBatch')).toBe('b1');
    expect(screen.getByText('3 of 4 tasks in b1')).toBeInTheDocument();
  });

  it('opens and closes the menu drawer on small screens', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    await userEvent.click(screen.getByRole('button', { name: 'Open the menu' }));
    const drawer = screen.getByRole('dialog', { name: 'Menu' });
    await userEvent.click(within(drawer).getByRole('link', { name: /Runs/ }));
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument();
    expect(await screen.findByRole('heading', { level: 1, name: 'Runs' })).toBeInTheDocument();
  });
});

describe('command palette', () => {
  it('opens with Ctrl+K and closes with Escape', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    await userEvent.keyboard('{Control>}k{/Control}');
    expect(screen.getByRole('dialog', { name: 'Command palette' })).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Search' })).toHaveFocus();
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('dialog', { name: 'Command palette' })).not.toBeInTheDocument();
  });

  it('opens from the search button and starts empty every time', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    await userEvent.click(screen.getByRole('button', { name: /Search runs, tasks and screens/ }));
    await userEvent.type(screen.getByRole('combobox', { name: 'Search' }), 'abc');
    await userEvent.keyboard('{Escape}');
    await userEvent.click(screen.getByRole('button', { name: /Search runs, tasks and screens/ }));
    expect(screen.getByRole('combobox', { name: 'Search' })).toHaveValue('');
  });

  it('jumps to a screen', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    await userEvent.keyboard('{Control>}k{/Control}');
    await userEvent.type(screen.getByRole('combobox', { name: 'Search' }), 'evals{Enter}');
    expect(await screen.findByRole('heading', { level: 1, name: 'Evals' })).toBeInTheDocument();
    expect(screen.queryByRole('dialog', { name: 'Command palette' })).not.toBeInTheDocument();
  });

  it('finds a task and opens the runs for it', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    await userEvent.keyboard('{Control>}k{/Control}');
    await userEvent.type(screen.getByRole('combobox', { name: 'Search' }), 'parent chain');
    const option = screen.getByRole('option', { name: /t3/ });
    await userEvent.click(option);
    // t3 ran once in each of the three batches.
    expect(await screen.findByText('3 of 12 runs')).toBeInTheDocument();
  });

  it('finds a run and moves with the arrow keys', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    await userEvent.keyboard('{Control>}k{/Control}');
    await userEvent.type(screen.getByRole('combobox', { name: 'Search' }), 'run_b2');
    const results = () => within(screen.getByRole('listbox')).getAllByRole('option');
    expect(results()).toHaveLength(4);
    expect(results()[0]).toHaveAttribute('aria-selected', 'true');
    await userEvent.keyboard('{ArrowDown}');
    expect(results()[1]).toHaveAttribute('aria-selected', 'true');
    await userEvent.keyboard('{ArrowUp}{ArrowUp}');
    expect(results()[0]).toHaveAttribute('aria-selected', 'true');
  });

  it('says when nothing matches', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    await userEvent.keyboard('{Control>}k{/Control}');
    await userEvent.type(screen.getByRole('combobox', { name: 'Search' }), 'zzzzzz');
    expect(screen.getByText(/No match/)).toBeInTheDocument();
  });
});

describe('route errors', () => {
  it('keeps the app alive when a screen throws, and offers a retry', async () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const broken = { ...makeIndex(), datasets: [{ ...makeIndex().datasets[0], tables: null }] };
    renderApp('/datasets', broken as unknown as ReturnType<typeof makeIndex>);
    expect(await screen.findByText('This screen hit a problem')).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Screens' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument();
    spy.mockRestore();
  });
});
