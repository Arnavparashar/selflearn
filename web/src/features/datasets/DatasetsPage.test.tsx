import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderApp } from '../../test/utils';

describe('Datasets', () => {
  it('shows one card per dataset with its tactic', async () => {
    renderApp('/datasets');
    expect(await screen.findByRole('heading', { level: 1, name: 'Datasets' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'ds1' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'ds2' })).toBeInTheDocument();
    expect(screen.getByText('Execution')).toBeInTheDocument();
    expect(screen.getByText('Discovery')).toBeInTheDocument();
  });

  it('marks only a dataset whose tasks are all in the test split as held out', async () => {
    renderApp('/datasets');
    const held = await screen.findAllByText('Held out');
    expect(held).toHaveLength(1);
    const card = held[0]?.closest('a');
    expect(within(card as HTMLElement).getByRole('heading', { name: 'ds2' })).toBeInTheDocument();
  });

  it('shows rows per table, time span, tasks per split and passes in the active batch', async () => {
    renderApp('/datasets');
    const card = (await screen.findByRole('heading', { level: 2, name: 'ds1' })).closest('a');
    const ds1 = within(card as HTMLElement);
    expect(ds1.getByText('2m 00s')).toBeInTheDocument();
    expect(ds1.getByText('process_events')).toBeInTheDocument();
    expect(ds1.getByText('100 events')).toBeInTheDocument();
    // ds1 has one learning task, one regression task and no test task.
    expect(ds1.getAllByText('1 task')).toHaveLength(2);
    expect(ds1.getByText('0 tasks')).toBeInTheDocument();
    expect(ds1.getByText('1/2 passed')).toBeInTheDocument();
  });

  it('links each card to the runs of that dataset', async () => {
    renderApp('/datasets');
    const card = (await screen.findByRole('heading', { level: 2, name: 'ds2' })).closest('a');
    expect(card).toHaveAttribute('href', '/runs?dataset=ds2&batch=all');
  });
});
