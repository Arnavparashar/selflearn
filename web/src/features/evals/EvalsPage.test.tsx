import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { makeIndex } from '../../test/fixture';
import { renderApp } from '../../test/utils';
import { defaultBaseline } from './EvalsPage';

describe('defaultBaseline', () => {
  const { batches } = makeIndex();
  const [b0, b1, b2] = batches;
  if (!b0 || !b1 || !b2) throw new Error('fixture needs three batches');

  it('prefers the latest earlier batch that ran something different', () => {
    expect(defaultBaseline(batches, b2).name).toBe('b0');
  });

  it('falls back to the previous batch, and to the batch itself when it is the only one', () => {
    expect(defaultBaseline([b1, b2], b2).name).toBe('b1');
    expect(defaultBaseline([b0], b0).name).toBe('b0');
  });
});

describe('Evals', () => {
  it('compares the latest batch with the last different one by default', async () => {
    renderApp('/evals');
    expect(await screen.findByRole('heading', { level: 1, name: 'Evals' })).toBeInTheDocument();
    expect(screen.getByLabelText('Compare')).toHaveValue('b0');
    expect(screen.getByLabelText('With')).toHaveValue('b2');
  });

  it('lists the tasks whose outcome changed', async () => {
    renderApp('/evals');
    const flips = await screen.findByRole('region', { name: /Tasks that changed outcome/ });
    expect(within(flips).getByText('t3')).toBeInTheDocument();
    expect(within(flips).getByText('Wrong result')).toBeInTheDocument();
    expect(within(flips).getByText('Step limit')).toBeInTheDocument();
    expect(
      within(flips).queryByText('Same configuration, so this is run-to-run noise'),
    ).not.toBeInTheDocument();
  });

  it('labels the flip list as noise when both batches ran the same configuration', async () => {
    renderApp('/evals?a=b1&b=b2');
    const flips = await screen.findByRole('region', { name: /Tasks that changed outcome/ });
    expect(within(flips).getByText('t2')).toBeInTheDocument();
    // b1 passed t2 and b2 did not: a lost pass, caused by nothing but run-to-run noise.
    expect(within(flips).getByText('lost a pass')).toBeInTheDocument();
    expect(
      within(flips).getByText('Same configuration, so this is run-to-run noise'),
    ).toBeInTheDocument();
  });

  it('says so when nothing changed', async () => {
    renderApp('/evals?a=b2&b=b2');
    expect(
      await screen.findByText('No task changed outcome between b2 and b2.'),
    ).toBeInTheDocument();
  });

  it('changes the comparison when a batch is picked', async () => {
    renderApp('/evals');
    await screen.findByRole('heading', { name: 'Evals' });
    await userEvent.selectOptions(screen.getByLabelText('Compare'), 'b1');
    expect(screen.getByLabelText('Compare')).toHaveValue('b1');
    expect(screen.getByLabelText('With')).toHaveValue('b2');
    expect(screen.getByText('Same configuration, so this is run-to-run noise')).toBeInTheDocument();
  });

  it('describes the charts for screen readers and shows the dataset matrix', async () => {
    renderApp('/evals?a=b0&b=b1');
    expect(
      await screen.findByRole('figure', {
        name: /Pass rate by split\. learning: b0 100%, b1 100%/,
      }),
    ).toBeInTheDocument();
    expect(screen.getByRole('figure', { name: /Pass rate by tier/ })).toBeInTheDocument();
    expect(screen.getByRole('figure', { name: 'Outcome counts by batch' })).toBeInTheDocument();
    const matrix = screen.getByRole('region', { name: 'Pass rate by dataset and batch' });
    expect(within(matrix).getByRole('link', { name: /ds1.*b1: 2 of 2 passed/ })).toHaveAttribute(
      'href',
      '/runs?batch=b1&dataset=ds1',
    );
  });
});
