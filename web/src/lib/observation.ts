export type Observation =
  | { kind: 'error'; message: string }
  | { kind: 'table'; header: string[]; rows: string[][]; footer: string; verdict?: string }
  | { kind: 'list'; items: string[] }
  | { kind: 'text'; text: string };

/** The last line of a result table: "(7 rows)", "(200+ rows, ...)" or "(1 of 40 rows shown; ...)". */
const FOOTER = /^\(\d+\+?(?: of \d+\+?)? rows?\b/;
const VERDICT = /^Submitted\. Verdict: ([a-z_]+)\./;
const NAME_LIST = /^[a-z_]+(, [a-z_]+)+$/;

/**
 * Read an agent observation (a compact text table, an error line, or a list of names) into a
 * structure the UI can render as a table. Anything it does not recognise stays plain text.
 */
export function parseObservation(text: string): Observation {
  const lines = text.split('\n');
  const first = lines[0] ?? '';
  if (/^(SQL error|Error|LLM error)\b/.test(first) || first.startsWith('Submitted SQL failed')) {
    return { kind: 'error', message: text };
  }
  let verdict: string | undefined;
  let body = lines;
  const v = VERDICT.exec(first);
  if (v) {
    verdict = v[1];
    body = lines.slice(1);
  }
  const footerIndex = body.findLastIndex((l) => FOOTER.test(l));
  if (footerIndex > 0) {
    const [head = '', ...rows] = body.slice(0, footerIndex);
    return {
      kind: 'table',
      header: head.split(' | '),
      rows: rows.map((r) => r.split(' | ')),
      footer: body[footerIndex] ?? '',
      ...(verdict ? { verdict } : {}),
    };
  }
  if (lines.length === 1 && NAME_LIST.test(first)) {
    return { kind: 'list', items: first.split(', ') };
  }
  return { kind: 'text', text };
}
