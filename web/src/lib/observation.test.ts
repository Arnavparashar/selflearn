import { describe, expect, it } from 'vitest';
import { parseObservation } from './observation';

describe('parseObservation', () => {
  it('reads a result table', () => {
    const obs = parseObservation('a | b\n1 | x\n2 | y\n(2 rows)');
    expect(obs).toEqual({
      kind: 'table',
      header: ['a', 'b'],
      rows: [
        ['1', 'x'],
        ['2', 'y'],
      ],
      footer: '(2 rows)',
    });
  });

  it('reads a single-column table and an empty result', () => {
    expect(parseObservation('process_name\nC:\\a.exe\n(1 rows)')).toMatchObject({
      kind: 'table',
      header: ['process_name'],
      rows: [['C:\\a.exe']],
    });
    expect(parseObservation('col\n(0 rows)')).toMatchObject({ kind: 'table', rows: [] });
  });

  it('recognises truncated and capped footers', () => {
    expect(
      parseObservation('a\n1\n(1 of 40 rows shown; output cut at 1500 characters)'),
    ).toMatchObject({
      kind: 'table',
      footer: '(1 of 40 rows shown; output cut at 1500 characters)',
    });
    expect(parseObservation('a\n1\n(200+ rows, result cap reached)')).toMatchObject({
      kind: 'table',
    });
  });

  it('splits off the verdict of a submission', () => {
    const obs = parseObservation('Submitted. Verdict: passed.\na\n1\n(1 rows)');
    expect(obs).toMatchObject({ kind: 'table', verdict: 'passed', header: ['a'] });
  });

  it('flags every kind of error', () => {
    for (const text of [
      'SQL error: no such column: x',
      'Error: unknown tool',
      'LLM error: HTTP 500',
      'Submitted SQL failed to run: boom',
    ]) {
      expect(parseObservation(text)).toEqual({ kind: 'error', message: text });
    }
  });

  it('reads a list of table names', () => {
    expect(parseObservation('file_events, logon_events, process_events')).toEqual({
      kind: 'list',
      items: ['file_events', 'logon_events', 'process_events'],
    });
  });

  it('leaves anything else as text', () => {
    expect(parseObservation('Stopped: the next prompt needs about 9000 tokens.')).toEqual({
      kind: 'text',
      text: 'Stopped: the next prompt needs about 9000 tokens.',
    });
  });
});
