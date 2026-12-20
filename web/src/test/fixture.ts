import type { Index, RunDetail, RunSummary, Stage } from '../schema/snapshot';

const STAGES: Stage[] = [
  ['retrieve', 'Retrieve memory', 'built', null, 'C12'],
  ['hunt', 'Hunt (ReAct)', 'built', null, 'C3, C4'],
  ['verify', 'Verify', 'built', null, 'C5'],
  ['diagnose', 'Diagnose', 'planned', 'M3', 'C7'],
  ['cluster', 'Cluster', 'planned', 'M3', 'C8'],
  ['reflect', 'Reflect', 'planned', 'M3', 'C9'],
  ['gate1', 'Gate 1 · quality', 'built', null, 'C10'],
  ['gate2', 'Gate 2 · regression', 'planned', 'M4', 'C11'],
  ['memory', 'Memory store', 'built', null, 'C12'],
].map(([id, name, status, milestone, component]) => ({
  id: id as string,
  name: name as string,
  status: status as 'built' | 'planned',
  milestone: milestone as string | null,
  component: component as string,
  description: `${name as string} description.`,
  module: status === 'built' ? `huntloop.${id as string}` : null,
}));

const TASKS = [
  ['t1', 'ds1', 'TA0002', 'easy', 'learning', 'Which process ran the encoded command?'],
  ['t2', 'ds1', 'TA0002', 'medium', 'regression', 'Which hosts made outbound connections?'],
  ['t3', 'ds2', 'TA0007', 'hard', 'test', 'Walk up the parent chain of the discovery tool.'],
  ['t4', 'ds2', 'TA0007', 'easy', 'test', 'Which program did powershell launch?'],
] as const;

type Outcome = 'passed' | 'wrong_result' | 'step_limit';

/** Outcome of each task in each batch. b1 and b2 differ only in t2: one flip of run-to-run noise. */
const OUTCOMES: Record<string, Record<string, Outcome>> = {
  b0: { t1: 'passed', t2: 'wrong_result', t3: 'wrong_result', t4: 'passed' },
  b1: { t1: 'passed', t2: 'passed', t3: 'step_limit', t4: 'passed' },
  b2: { t1: 'passed', t2: 'wrong_result', t3: 'step_limit', t4: 'passed' },
};
const STARTS: Record<string, string> = {
  b0: '2026-01-01T10:00:00+00:00',
  b1: '2026-01-02T10:00:00+00:00',
  b2: '2026-01-03T10:00:00+00:00',
};
const FINGERPRINT: Record<string, string> = { b0: 'aaa', b1: 'bbb', b2: 'bbb' };

function run(batch: string, task: (typeof TASKS)[number], i: number): RunSummary {
  const outcome = OUTCOMES[batch]?.[task[0]] ?? 'wrong_result';
  const passed = outcome === 'passed';
  return {
    run_id: `run_${batch}_${task[0]}`,
    batch,
    task_id: task[0],
    dataset: task[1],
    tactic: task[2],
    tier: task[3],
    split: task[4],
    mode: 'baseline',
    outcome,
    passed,
    steps: outcome === 'step_limit' ? 15 : 2 + i,
    prompt_tokens: 7000 + i * 100,
    completion_tokens: 40 + i,
    latency_ms: 15000 + i * 1000,
    wall_s: 15 + i,
    precision: passed ? 1 : 0.5,
    recall: 1,
    f1: passed ? 1 : 0.67,
    started_at: (STARTS[batch] ?? '').replace('10:00:00', `10:0${String(i)}:00`),
    actor_model: 'test-model',
    prompt_version: 'v1',
    memory_version: 0,
    is_latest: true,
  };
}

const RUNS = ['b0', 'b1', 'b2'].flatMap((b) => TASKS.map((t, i) => run(b, t, i)));

function batch(name: string): Index['batches'][number] {
  const runs = RUNS.filter((r) => r.batch === name);
  const passed = runs.filter((r) => r.passed).length;
  const outcomes: Record<string, number> = {};
  for (const r of runs) outcomes[r.outcome] = (outcomes[r.outcome] ?? 0) + 1;
  return {
    name,
    mode: 'baseline',
    actor_models: ['test-model'],
    prompt_versions: ['v1'],
    started_at: STARTS[name] ?? '',
    finished_at: STARTS[name] ?? '',
    runs_recorded: runs.length,
    tasks_finished: runs.length,
    passed,
    pass_rate: passed / runs.length,
    outcomes,
    mean_steps: runs.reduce((a, r) => a + r.steps, 0) / runs.length,
    mean_prompt_tokens: 7150,
    mean_completion_tokens: 41.5,
    mean_latency_ms: 16500,
    wall_s: 66,
    input_fingerprint: FINGERPRINT[name] ?? '',
  };
}

/** A small, valid snapshot: 4 tasks, 2 datasets, 3 batches (b1 and b2 share a fingerprint). */
export function makeIndex(): Index {
  return {
    schema_version: 1,
    generated_at: '2026-01-04T00:00:00+00:00',
    huntloop_version: '0.1.0',
    prompt_versions: ['v1'],
    models: { actor: 'test-model', reflector: 'CHANGE_ME' },
    datasets: [
      {
        id: 'ds1',
        tactic_id: 'TA0002',
        tactic_name: 'Execution',
        tables: { process_events: 10, raw_events: 100 },
        span_start: '2020-01-01 10:00:00.000',
        span_end: '2020-01-01 10:02:00.000',
      },
      {
        id: 'ds2',
        tactic_id: 'TA0007',
        tactic_name: 'Discovery',
        tables: { process_events: 5, raw_events: 50 },
        span_start: '2020-01-01 11:00:00.000',
        span_end: '2020-01-01 11:01:00.000',
      },
    ],
    tasks: TASKS.map((t) => ({
      task_id: t[0],
      dataset: t[1],
      tactic: t[2],
      tier: t[3],
      split: t[4],
      question: t[5],
      gold_sql: 'SELECT 1',
      ordered: false,
    })),
    batches: ['b0', 'b1', 'b2'].map(batch),
    runs: RUNS,
    harness: STAGES,
  };
}

/** A failed run with four steps: a list, a SQL error, a result table and a submit. */
export function makeRunDetail(runId = 'run_b2_t2'): RunDetail {
  const summary = RUNS.find((r) => r.run_id === runId) ?? RUNS[0];
  if (!summary) throw new Error('fixture has no runs');
  const step = (
    index: number,
    tool: string,
    args: Record<string, unknown>,
    observation: string,
    thought = '',
  ) => ({
    index,
    thought,
    tool,
    args,
    observation,
    latency_ms: 1200,
    prompt_tokens: 3000,
    completion_tokens: 30,
  });
  return {
    ...summary,
    steps_detail: [
      step(1, 'list_tables', {}, 'file_events, process_events', 'look around'),
      step(
        2,
        'run_sql',
        { query: 'SELECT nope FROM process_events' },
        'SQL error: no such column: nope',
      ),
      step(
        3,
        'run_sql',
        { query: "SELECT host FROM process_events WHERE host = 'a'" },
        'host\na\n(1 rows)',
      ),
      step(
        4,
        'submit_answer',
        { sql: 'SELECT host FROM process_events' },
        'Submitted. Verdict: wrong_result.\nhost\na\nb\n(2 rows)',
      ),
    ],
    submitted_sql: 'SELECT host FROM process_events',
    submitted_columns: ['host'],
    submitted_rows: [['a'], ['b']],
    submitted_row_status: ['matched', 'extra'],
    gold_columns: ['host'],
    gold_rows: [['a'], ['c']],
    gold_row_status: ['matched', 'missing'],
    verification: { passed: false, precision: 0.5, recall: 0.5, f1: 0.5 },
  };
}
