import { describe, expect, it } from 'vitest';
import { tokenizeSql } from './sql';

const types = (sql: string) =>
  tokenizeSql(sql)
    .filter((t) => t.type !== 'space')
    .map((t) => [t.type, t.text]);

describe('tokenizeSql', () => {
  it('never loses or changes any text', () => {
    const sql =
      "SELECT DISTINCT p.process_path, COUNT(*)\nFROM t -- note\nWHERE x = 'it''s' AND y >= 3.5;";
    expect(
      tokenizeSql(sql)
        .map((t) => t.text)
        .join(''),
    ).toBe(sql);
  });

  it('marks keywords, identifiers, numbers and punctuation', () => {
    expect(types('select a from t where n = 3')).toEqual([
      ['keyword', 'select'],
      ['identifier', 'a'],
      ['keyword', 'from'],
      ['identifier', 't'],
      ['keyword', 'where'],
      ['identifier', 'n'],
      ['punct', '='],
      ['number', '3'],
    ]);
  });

  it('marks strings, including doubled quotes and an unterminated string', () => {
    expect(types("'it''s'")).toEqual([['string', "'it''s'"]]);
    expect(types("'open")).toEqual([['string', "'open"]]);
  });

  it('marks quoted identifiers and line comments', () => {
    expect(types('"my col" -- why')).toEqual([
      ['identifier', '"my col"'],
      ['comment', '-- why'],
    ]);
  });

  it('marks a name before a bracket as a function, and keeps keyword functions as keywords', () => {
    expect(types('substr(a)')[0]).toEqual(['function', 'substr']);
    expect(types('COUNT(*)')[0]).toEqual(['keyword', 'COUNT']);
  });

  it('handles dotted names as one identifier and empty input', () => {
    expect(types('p.process_path')).toEqual([['identifier', 'p.process_path']]);
    expect(tokenizeSql('')).toEqual([]);
  });
});
