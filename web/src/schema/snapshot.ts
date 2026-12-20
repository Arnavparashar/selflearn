import { z } from 'zod';

/** Mirrors `src/huntloop/dashboard/models.py`. Bump `SCHEMA_VERSION` in both places together. */
export const SCHEMA_VERSION = 1;

const tier = z.enum(['easy', 'medium', 'hard']);
const split = z.enum(['learning', 'regression', 'test']);
const row = z.array(z.unknown());

export const stageSchema = z.object({
  id: z.string(),
  name: z.string(),
  status: z.enum(['built', 'planned']),
  milestone: z.string().nullable(),
  component: z.string(),
  description: z.string(),
  module: z.string().nullable(),
});

export const datasetSchema = z.object({
  id: z.string(),
  tactic_id: z.string(),
  tactic_name: z.string(),
  tables: z.record(z.string(), z.number()),
  span_start: z.string().nullable(),
  span_end: z.string().nullable(),
});

export const taskSchema = z.object({
  task_id: z.string(),
  dataset: z.string(),
  tactic: z.string(),
  tier,
  split,
  question: z.string(),
  gold_sql: z.string(),
  ordered: z.boolean(),
});

export const batchSchema = z.object({
  name: z.string(),
  mode: z.string(),
  actor_models: z.array(z.string()),
  prompt_versions: z.array(z.string()),
  started_at: z.string(),
  finished_at: z.string(),
  runs_recorded: z.number(),
  tasks_finished: z.number(),
  passed: z.number(),
  pass_rate: z.number(),
  outcomes: z.record(z.string(), z.number()),
  mean_steps: z.number(),
  mean_prompt_tokens: z.number(),
  mean_completion_tokens: z.number(),
  mean_latency_ms: z.number(),
  wall_s: z.number(),
  input_fingerprint: z.string(),
});

export const runSummarySchema = z.object({
  run_id: z.string(),
  batch: z.string(),
  task_id: z.string(),
  dataset: z.string(),
  tier,
  split,
  tactic: z.string(),
  mode: z.string(),
  outcome: z.string(),
  passed: z.boolean(),
  steps: z.number(),
  prompt_tokens: z.number(),
  completion_tokens: z.number(),
  latency_ms: z.number(),
  wall_s: z.number(),
  precision: z.number(),
  recall: z.number(),
  f1: z.number(),
  started_at: z.string(),
  actor_model: z.string(),
  prompt_version: z.string(),
  memory_version: z.number(),
  is_latest: z.boolean(),
});

export const stepSchema = z.object({
  index: z.number(),
  thought: z.string(),
  tool: z.string(),
  args: z.record(z.string(), z.unknown()),
  observation: z.string(),
  latency_ms: z.number(),
  prompt_tokens: z.number(),
  completion_tokens: z.number(),
});

export const runDetailSchema = runSummarySchema.extend({
  steps_detail: z.array(stepSchema),
  submitted_sql: z.string().nullable(),
  submitted_columns: z.array(z.string()).nullable(),
  submitted_rows: z.array(row).nullable(),
  submitted_row_status: z.array(z.enum(['matched', 'extra'])).nullable(),
  gold_columns: z.array(z.string()),
  gold_rows: z.array(row),
  gold_row_status: z.array(z.enum(['matched', 'missing'])),
  verification: z.object({
    passed: z.boolean(),
    precision: z.number(),
    recall: z.number(),
    f1: z.number(),
  }),
});

export const memorySchema = z.object({
  current_version: z.number(),
  versions: z.array(
    z.object({
      store_version: z.number(),
      created_at: z.string(),
      reason: z.string(),
      item_count: z.number(),
    }),
  ),
  items: z.array(
    z.object({
      id: z.string(),
      kind: z.string(),
      title: z.string(),
      description: z.string(),
      content: z.string(),
      bucket: z.string(),
      attack_tactics: z.array(z.string()),
      source_traces: z.array(z.string()),
    }),
  ),
});

export const indexSchema = z.object({
  schema_version: z.number(),
  generated_at: z.string(),
  huntloop_version: z.string(),
  prompt_versions: z.array(z.string()),
  models: z.object({ actor: z.string(), reflector: z.string() }),
  datasets: z.array(datasetSchema),
  tasks: z.array(taskSchema),
  batches: z.array(batchSchema),
  runs: z.array(runSummarySchema),
  harness: z.array(stageSchema),
  memory: memorySchema.optional(),
});

export type Tier = z.infer<typeof tier>;
export type Split = z.infer<typeof split>;
export type Stage = z.infer<typeof stageSchema>;
export type Dataset = z.infer<typeof datasetSchema>;
export type Task = z.infer<typeof taskSchema>;
export type Batch = z.infer<typeof batchSchema>;
export type RunSummary = z.infer<typeof runSummarySchema>;
export type Step = z.infer<typeof stepSchema>;
export type RunDetail = z.infer<typeof runDetailSchema>;
export type Index = z.infer<typeof indexSchema>;
