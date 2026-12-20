import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { makeIndex } from '../../test/fixture';
import { renderApp } from '../../test/utils';

describe('Overview', () => {
  it('shows the headline numbers for the latest batch', async () => {
    renderApp('/');
    expect(await screen.findByRole('heading', { level: 1, name: 'Overview' })).toBeInTheDocument();
    // b2 passed 2 of 4 tasks; one of its two test tasks passed.
    expect(screen.getByText('2 of 4 tasks in b2')).toBeInTheDocument();
    expect(screen.getAllByText('50.0%').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('1 of 2 unseen-dataset tasks')).toBeInTheDocument();
    expect(screen.getByText(/Steps per task/)).toBeInTheDocument();
    expect(screen.getByText(/Time per task/)).toBeInTheDocument();
  });

  it('shows the noise floor when two batches ran the same configuration', async () => {
    renderApp('/');
    expect(await screen.findByText('Noise floor')).toBeInTheDocument();
    expect(screen.getByText('1 flip')).toBeInTheDocument();
    expect(screen.getByText('b1 vs b2, same config')).toBeInTheDocument();
  });

  it('leaves the noise floor out when no other batch is comparable', async () => {
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    await userEvent.selectOptions(screen.getByLabelText('Active batch'), 'b0');
    expect(screen.queryByText('Noise floor')).not.toBeInTheDocument();
    expect(screen.getByText('2 of 4 tasks in b0')).toBeInTheDocument();
  });

  it('lists the recent runs and how runs ended', async () => {
    renderApp('/');
    const recent = await screen.findByRole('region', { name: 'Recent runs' });
    expect(within(recent).getAllByRole('link').length).toBeGreaterThanOrEqual(4);
    const outcomes = screen.getByRole('region', { name: 'How runs ended' });
    expect(
      within(outcomes).getByRole('img', { name: /learning split: Passed 1/ }),
    ).toBeInTheDocument();
    expect(within(outcomes).getByText('Step limit')).toBeInTheDocument();
  });

  it('describes every stage of the harness, built and planned', async () => {
    renderApp('/');
    const hero = await screen.findByRole('region', { name: 'Self-evolving harness' });
    for (const stage of makeIndex().harness) {
      const button = within(hero).getByRole('button', {
        name: new RegExp(`^${stage.name.replace(/[()·]/g, '.')}`),
      });
      expect(button).toBeInTheDocument();
    }
    expect(within(hero).getAllByText('planned · M3')).toHaveLength(3);
    expect(within(hero).getByText('planned · M4')).toBeInTheDocument();
    // Hunt and Verify ran, so both read "active"; the other built stages are idle.
    expect(within(hero).getAllByText('active')).toHaveLength(2);
    expect(within(hero).getAllByText('idle')).toHaveLength(3);
  });

  it('shows a planned stage in the inspector when it is selected', async () => {
    renderApp('/');
    const hero = await screen.findByRole('region', { name: 'Self-evolving harness' });
    expect(
      screen.getByRole('complementary', { name: /Hunt \(ReAct\) inspector/ }),
    ).toBeInTheDocument();
    await userEvent.click(within(hero).getByRole('button', { name: /^Gate 2/ }));
    const inspector = screen.getByRole('complementary', { name: /Gate 2 · regression inspector/ });
    expect(within(inspector).getByText('Planned · M4')).toBeInTheDocument();
    expect(within(inspector).getByText(/Not built yet\.\s*Planned for M4/)).toBeInTheDocument();
    expect(within(hero).getByRole('button', { name: /^Gate 2/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('shows built stage numbers and switches inspector tabs', async () => {
    renderApp('/');
    const hero = await screen.findByRole('region', { name: 'Self-evolving harness' });
    await userEvent.click(within(hero).getByRole('button', { name: /^Verify/ }));
    const inspector = screen.getByRole('complementary', { name: /Verify inspector/ });
    expect(within(inspector).getByText('Pass rate')).toBeInTheDocument();
    await userEvent.click(within(inspector).getByRole('tab', { name: 'Related runs' }));
    expect(within(inspector).getByRole('link', { name: 'Open the runs' })).toBeInTheDocument();
  });
});
