import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { renderApp, stubRunFetch } from '../../test/utils';

const rowsOf = () => screen.getAllByRole('row').slice(1);

describe('Runs', () => {
  it('shows the active batch by default', async () => {
    renderApp('/runs');
    expect(await screen.findByText('4 of 4 runs')).toBeInTheDocument();
    expect(rowsOf()).toHaveLength(4);
    expect(screen.queryByRole('columnheader', { name: /batch/i })).not.toBeInTheDocument();
  });

  it('reads filters from the URL', async () => {
    renderApp('/runs?batch=all&tier=hard&outcome=step_limit');
    expect(await screen.findByText('2 of 12 runs')).toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: /batch/i })).toBeInTheDocument();
    expect(screen.getByLabelText('Tier')).toHaveValue('hard');
    expect(screen.getByLabelText('Outcome')).toHaveValue('step_limit');
  });

  it('filters when a control changes, and clears', async () => {
    renderApp('/runs');
    await screen.findByText('4 of 4 runs');
    await userEvent.selectOptions(screen.getByLabelText('Outcome'), 'passed');
    expect(screen.getByText('2 of 4 runs')).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Split'), 'test');
    expect(screen.getByText('1 of 4 runs')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Clear' }));
    expect(screen.getByText('4 of 4 runs')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Clear' })).not.toBeInTheDocument();
  });

  it('searches by task id', async () => {
    renderApp('/runs');
    await screen.findByText('4 of 4 runs');
    await userEvent.type(screen.getByLabelText('Search'), 't3');
    expect(screen.getByText('1 of 4 runs')).toBeInTheDocument();
    expect(within(rowsOf()[0] as HTMLElement).getByText('t3')).toBeInTheDocument();
  });

  it('explains an empty result', async () => {
    renderApp('/runs?q=nothing-matches');
    expect(await screen.findByText(/No runs match these filters/)).toBeInTheDocument();
    expect(screen.getByText('0 of 4 runs')).toBeInTheDocument();
  });

  it('sorts when a header is clicked, and marks the sort direction', async () => {
    renderApp('/runs');
    await screen.findByText('4 of 4 runs');
    const taskHeader = screen.getByRole('columnheader', { name: /task/i });
    await userEvent.click(within(taskHeader).getByRole('button'));
    expect(taskHeader).toHaveAttribute('aria-sort', 'ascending');
    expect(within(rowsOf()[0] as HTMLElement).getByText('t1')).toBeInTheDocument();
    await userEvent.click(within(taskHeader).getByRole('button'));
    expect(taskHeader).toHaveAttribute('aria-sort', 'descending');
    expect(within(rowsOf()[0] as HTMLElement).getByText('t4')).toBeInTheDocument();
  });

  it('opens a trace when a row is clicked', async () => {
    stubRunFetch();
    renderApp('/runs');
    await screen.findByText('4 of 4 runs');
    await userEvent.click(
      within(rowsOf()[0] as HTMLElement).getAllByRole('cell')[0] as HTMLElement,
    );
    expect(await screen.findByRole('heading', { level: 1 })).toBeInTheDocument();
    expect(
      within(screen.getByRole('main')).getByRole('link', { name: /Runs/ }),
    ).toBeInTheDocument();
  });
});
