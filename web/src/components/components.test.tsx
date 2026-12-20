import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Activity, Info } from 'lucide-react';
import { describe, expect, it } from 'vitest';
import { CountUp } from './CountUp';
import { InspectorPanel } from './InspectorPanel';
import { KpiTile } from './KpiTile';
import { OutcomePill, ScoreBar } from './Pills';
import { ResultTable } from './ResultTable';
import { SqlBlock } from './SqlBlock';
import { StackedBar } from './StackedBar';

describe('OutcomePill and ScoreBar', () => {
  it('labels each outcome and explains it in a tooltip', () => {
    render(<OutcomePill outcome="step_limit" />);
    expect(screen.getByText('Step limit')).toHaveAttribute(
      'title',
      expect.stringContaining('every step'),
    );
  });

  it('falls back to a neutral pill for an unknown outcome', () => {
    render(<OutcomePill outcome="mystery" />);
    expect(screen.getByText('mystery')).toBeInTheDocument();
  });

  it('shows a score with two decimals and clamps the bar', () => {
    render(<ScoreBar value={1.4} />);
    expect(screen.getByText('1.40')).toBeInTheDocument();
    expect(screen.getByTitle('100%')).toBeInTheDocument();
  });
});

describe('StackedBar', () => {
  it('describes its segments for screen readers', () => {
    render(<StackedBar counts={{ passed: 3, wrong_result: 1 }} label="Test split" />);
    expect(
      screen.getByRole('img', { name: 'Test split: Passed 3, Wrong result 1' }),
    ).toBeInTheDocument();
  });

  it('copes with no runs', () => {
    render(<StackedBar counts={{}} label="Empty" />);
    expect(screen.getByRole('img', { name: 'Empty: no runs' })).toBeInTheDocument();
  });
});

describe('ResultTable', () => {
  it('shows NULL, numbers and generic headers for extra columns', () => {
    render(<ResultTable columns={['a']} rows={[[null, 5]]} caption="rows" />);
    expect(screen.getByRole('table', { name: 'rows' })).toBeInTheDocument();
    expect(screen.getByText('NULL')).toBeInTheDocument();
    expect(screen.getByText('5')).toBeInTheDocument();
    expect(screen.getByText('col 2')).toBeInTheDocument();
  });

  it('says when there are no rows', () => {
    render(<ResultTable columns={['a']} rows={[]} />);
    expect(screen.getByText('No rows')).toBeInTheDocument();
  });
});

describe('SqlBlock', () => {
  it('colours keywords, strings and numbers', () => {
    render(<SqlBlock sql="SELECT 'x', 1 FROM t" />);
    expect(screen.getByText('SELECT')).toHaveClass('text-accent-text');
    expect(screen.getByText("'x'")).toHaveClass('text-passed');
    expect(screen.getByText('1')).toHaveClass('text-orange');
  });
});

describe('CountUp', () => {
  it('shows the final value at once when motion is reduced', () => {
    render(<CountUp value={37.5} format={(n) => `${n.toFixed(1)}%`} />);
    expect(screen.getByText('37.5%')).toBeInTheDocument();
  });
});

describe('KpiTile', () => {
  it('shows the label, value, sub-line and a delta', () => {
    render(
      <KpiTile
        icon={Activity}
        label="Pass rate"
        value="27.5%"
        sub="11 of 40"
        delta={{ label: '-10.0 pts', direction: 'down', good: false }}
        spark={[0, 1, 0.5]}
      />,
    );
    expect(screen.getByText('Pass rate')).toBeInTheDocument();
    expect(screen.getByText('27.5%')).toBeInTheDocument();
    expect(screen.getByText('-10.0 pts')).toHaveClass('text-submit-sql-error');
  });

  it('colours a good change green and a neutral one gray', () => {
    const { rerender } = render(
      <KpiTile
        icon={Activity}
        label="a"
        value="1"
        sub="s"
        delta={{ label: '+1', direction: 'up', good: true }}
      />,
    );
    expect(screen.getByText('+1')).toHaveClass('text-passed');
    rerender(
      <KpiTile
        icon={Activity}
        label="a"
        value="1"
        sub="s"
        delta={{ label: '0', direction: 'flat', good: null }}
      />,
    );
    expect(screen.getByText('0')).toHaveClass('text-muted');
  });
});

describe('InspectorPanel', () => {
  const tabs = [
    { id: 'a', label: 'About', icon: Info, content: <p>about text</p> },
    { id: 'b', label: 'More', icon: Activity, content: <p>more text</p> },
  ];

  it('shows the heading, three stats, chips and the output block', () => {
    render(
      <InspectorPanel
        eyebrow="Run"
        title="Title"
        stats={[
          { label: 'One', value: '1' },
          { label: 'Two', value: '2' },
          { label: 'Three', value: '3' },
        ]}
        chips={<span>chip</span>}
        output={{ text: 'out' }}
      />,
    );
    expect(screen.getByRole('complementary', { name: 'Title inspector' })).toBeInTheDocument();
    expect(screen.getByText('Two')).toBeInTheDocument();
    expect(screen.getByText('chip')).toBeInTheDocument();
    expect(screen.getByText('Last output')).toBeInTheDocument();
    expect(screen.getByText('out')).toBeInTheDocument();
  });

  it('switches tabs and marks the selected one', async () => {
    render(<InspectorPanel title="T" stats={[]} tabs={tabs} />);
    expect(screen.getByText('about text')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('tab', { name: 'More' }));
    expect(screen.getByText('more text')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'More' })).toHaveAttribute('aria-selected', 'true');
  });

  it('does not draw a tab row for a single tab', () => {
    render(<InspectorPanel title="T" stats={[]} tabs={tabs.slice(0, 1)} />);
    expect(screen.queryByRole('tablist')).not.toBeInTheDocument();
    expect(screen.getByText('about text')).toBeInTheDocument();
  });
});
