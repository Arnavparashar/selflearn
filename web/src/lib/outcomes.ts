/** Every outcome a run can end in, in display order, with its colour token. */
export const OUTCOMES = [
  'passed',
  'wrong_result',
  'submit_sql_error',
  'step_limit',
  'context_budget',
  'llm_error',
] as const;

export type Outcome = (typeof OUTCOMES)[number];

interface OutcomeMeta {
  label: string;
  /** CSS variable holding the outcome colour. */
  color: string;
  /** Tailwind text colour class (from the same token). */
  text: string;
  hint: string;
}

const META: Record<Outcome, OutcomeMeta> = {
  passed: {
    label: 'Passed',
    color: 'var(--passed)',
    text: 'text-passed',
    hint: 'The submitted rows equal the gold rows.',
  },
  wrong_result: {
    label: 'Wrong result',
    color: 'var(--wrong-result)',
    text: 'text-wrong-result',
    hint: 'The submitted SELECT ran but returned different rows.',
  },
  submit_sql_error: {
    label: 'SQL error',
    color: 'var(--submit-sql-error)',
    text: 'text-submit-sql-error',
    hint: 'The submitted statement failed to run.',
  },
  step_limit: {
    label: 'Step limit',
    color: 'var(--step-limit)',
    text: 'text-step-limit',
    hint: 'The agent used every step without submitting.',
  },
  context_budget: {
    label: 'Context budget',
    color: 'var(--context-budget)',
    text: 'text-context-budget',
    hint: 'The next prompt would not fit in the model context.',
  },
  llm_error: {
    label: 'LLM error',
    color: 'var(--llm-error)',
    text: 'text-llm-error',
    hint: 'The model call failed.',
  },
};

export function isOutcome(value: string): value is Outcome {
  return (OUTCOMES as readonly string[]).includes(value);
}

/** Metadata for an outcome string; unknown outcomes fall back to the neutral gray. */
export function outcomeMeta(value: string): OutcomeMeta {
  return isOutcome(value) ? META[value] : { ...META.llm_error, label: value };
}
