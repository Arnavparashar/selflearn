import { readdirSync, readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { makeIndex, makeRunDetail } from '../test/fixture';
import { indexSchema, memorySchema, runDetailSchema, SCHEMA_VERSION } from './snapshot';

describe('snapshot schema', () => {
  it('accepts the fixture snapshot and run', () => {
    expect(indexSchema.safeParse(makeIndex()).success).toBe(true);
    expect(runDetailSchema.safeParse(makeRunDetail()).success).toBe(true);
  });

  it('treats the memory key as optional, and validates it when present', () => {
    const index = makeIndex();
    expect('memory' in index).toBe(false);
    const memory = {
      current_version: 1,
      versions: [{ store_version: 1, created_at: 'x', reason: 'first', item_count: 1 }],
      items: [
        {
          id: 'm1',
          kind: 'lesson',
          title: 't',
          description: 'd',
          content: 'c',
          bucket: 'planning',
          attack_tactics: [],
          source_traces: ['run_1'],
        },
      ],
    };
    expect(indexSchema.safeParse({ ...index, memory }).success).toBe(true);
    expect(memorySchema.safeParse({ ...memory, items: [{ id: 1 }] }).success).toBe(false);
  });

  it('rejects a snapshot with a missing or mistyped field', () => {
    const bad = { ...makeIndex(), runs: [{ run_id: 5 }] };
    expect(indexSchema.safeParse(bad).success).toBe(false);
    const noModels: Record<string, unknown> = { ...makeIndex() };
    delete noModels['models'];
    expect(indexSchema.safeParse(noModels).success).toBe(false);
  });

  it('rejects an unknown tier, split or stage status', () => {
    const index = makeIndex();
    const task = index.tasks[0];
    const stage = index.harness[0];
    if (!task || !stage) throw new Error('fixture is empty');
    expect(indexSchema.safeParse({ ...index, tasks: [{ ...task, tier: 'trivial' }] }).success).toBe(
      false,
    );
    expect(indexSchema.safeParse({ ...index, tasks: [{ ...task, split: 'train' }] }).success).toBe(
      false,
    );
    expect(
      indexSchema.safeParse({ ...index, harness: [{ ...stage, status: 'maybe' }] }).success,
    ).toBe(false);
  });

  it('uses the same schema version as the exporter', () => {
    expect(SCHEMA_VERSION).toBe(1);
  });
});

describe('the committed snapshot', () => {
  // The contract test: whatever `python -m huntloop export-dashboard` wrote must parse.
  const dir = 'public/data';
  it('index.json parses and has every stage of the harness', () => {
    const raw: unknown = JSON.parse(readFileSync(`${dir}/index.json`, 'utf8'));
    const parsed = indexSchema.parse(raw);
    expect(parsed.schema_version).toBe(SCHEMA_VERSION);
    expect(parsed.harness).toHaveLength(9);
    expect(parsed.runs.length).toBeGreaterThan(0);
  });

  it('every run file parses and matches its summary row', () => {
    const index = indexSchema.parse(JSON.parse(readFileSync(`${dir}/index.json`, 'utf8')));
    const files = readdirSync(`${dir}/runs`).filter((f) => f.endsWith('.json'));
    expect(files).toHaveLength(index.runs.length);
    for (const file of files) {
      const run = runDetailSchema.parse(JSON.parse(readFileSync(`${dir}/runs/${file}`, 'utf8')));
      const summary = index.runs.find((r) => r.run_id === run.run_id);
      expect(summary?.outcome).toBe(run.outcome);
      expect(run.steps_detail).toHaveLength(run.steps);
      expect(run.gold_row_status).toHaveLength(run.gold_rows.length);
    }
  });
});
