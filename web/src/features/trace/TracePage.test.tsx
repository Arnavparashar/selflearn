import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { renderApp, stubRunFetch } from '../../test/utils';

describe('Trace inspector', () => {
  it('shows the question, the chips and the outcome', async () => {
    stubRunFetch();
    renderApp('/runs/run_b2_t2');
    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Which hosts made outbound connections?',
      }),
    ).toBeInTheDocument();
    expect(screen.getAllByText('Wrong result').length).toBeGreaterThan(0);
    expect(screen.getByText('TA0002 Execution')).toBeInTheDocument();
    expect(screen.getByText('regression split')).toBeInTheDocument();
    expect(screen.getByText('medium')).toBeInTheDocument();
  });

  it('renders every step with highlighted SQL, errors and result tables', async () => {
    stubRunFetch();
    renderApp('/runs/run_b2_t2');
    await screen.findByRole('heading', { level: 1 });
    const stepItems = [...document.querySelectorAll<HTMLElement>('li[id^="step-"]')];
    expect(stepItems).toHaveLength(4);
    expect(within(stepItems[0] as HTMLElement).getByText('Thought')).toBeInTheDocument();
    expect(within(stepItems[0] as HTMLElement).getByText('file_events')).toBeInTheDocument();
    const failed = within(stepItems[1] as HTMLElement);
    expect(failed.getByRole('alert')).toHaveTextContent('no such column: nope');
    expect(failed.getByText('SELECT')).toHaveClass('text-accent-text');
    expect(within(stepItems[2] as HTMLElement).getByRole('table')).toBeInTheDocument();
    expect(
      within(stepItems[3] as HTMLElement).getByText(/Verdict: wrong result/),
    ).toBeInTheDocument();
  });

  it('tints matched, extra and missing rows in the comparison', async () => {
    stubRunFetch();
    renderApp('/runs/run_b2_t2');
    const compare = await screen.findByRole('region', { name: /Submitted result vs gold result/ });
    const submitted = within(compare).getByRole('table', { name: 'Rows the agent submitted' });
    const gold = within(compare).getByRole('table', { name: 'Rows of the gold result' });
    expect(within(submitted).getByTitle('matched')).toBeInTheDocument();
    expect(within(submitted).getByTitle('extra')).toBeInTheDocument();
    expect(within(gold).getByTitle('matched')).toBeInTheDocument();
    expect(within(gold).getByTitle('missing')).toBeInTheDocument();
  });

  it('shows run metadata in the inspector panel', async () => {
    stubRunFetch();
    renderApp('/runs/run_b2_t2');
    const panel = await screen.findByRole('complementary', { name: /run_b2_t2 inspector/ });
    expect(within(panel).getByText('Prompt version')).toBeInTheDocument();
    expect(within(panel).getByText('test-model')).toBeInTheDocument();
    await userEvent.click(within(panel).getByRole('tab', { name: 'Scores' }));
    expect(within(panel).getByText('Precision')).toBeInTheDocument();
  });

  it('moves between steps with j and k', async () => {
    stubRunFetch();
    renderApp('/runs/run_b2_t2');
    await screen.findByRole('heading', { level: 1 });
    const current = () => document.querySelector('[aria-current="step"]')?.id;
    expect(current()).toBe('step-1');
    await userEvent.keyboard('j');
    expect(current()).toBe('step-2');
    await userEvent.keyboard('jj');
    expect(current()).toBe('step-4');
    await userEvent.keyboard('j');
    expect(current()).toBe('step-4');
    await userEvent.keyboard('kk');
    expect(current()).toBe('step-2');
  });

  it('returns to the runs table on Escape', async () => {
    stubRunFetch();
    renderApp('/runs/run_b2_t2');
    await screen.findByRole('heading', { level: 1 });
    await userEvent.keyboard('{Escape}');
    expect(await screen.findByRole('heading', { level: 1, name: 'Runs' })).toBeInTheDocument();
  });

  it('shows a skeleton while the run loads', async () => {
    vi.stubGlobal('fetch', () => new Promise<Response>(() => undefined));
    renderApp('/runs/run_b2_t2');
    expect(await screen.findByRole('status', { name: 'Loading the run' })).toBeInTheDocument();
  });

  it('explains a run that is not in the snapshot', async () => {
    renderApp('/runs/run_missing');
    expect(await screen.findByText('This run is not in the snapshot')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Back to runs' })).toBeInTheDocument();
  });

  it('explains a run file that cannot be loaded', async () => {
    vi.stubGlobal('fetch', () => Promise.resolve(new Response('boom', { status: 500 })));
    renderApp('/runs/run_b2_t1');
    await waitFor(() => {
      expect(screen.getByText('The run could not be loaded')).toBeInTheDocument();
    });
  });
});
