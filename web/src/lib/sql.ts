export type SqlTokenType =
  'keyword' | 'string' | 'number' | 'comment' | 'function' | 'identifier' | 'punct' | 'space';

export interface SqlToken {
  type: SqlTokenType;
  text: string;
}

const KEYWORDS = new Set(
  (
    'select distinct from where and or not in is null like glob between join left right inner outer cross on ' +
    'group by order having limit offset as union all case when then else end asc desc with recursive ' +
    'exists count sum min max avg cast over partition escape using natural values insert update delete'
  ).split(' '),
);

const TOKEN =
  /(--[^\n]*)|('(?:[^']|'')*'?)|("(?:[^"]|"")*"?)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z_0-9.$]*)|(\s+)|(.)/gy;

/**
 * Split SQL into tokens for syntax highlighting. It is a display tokenizer, not a parser: it
 * never fails and `tokens.map(t => t.text).join('')` always equals the input.
 */
export function tokenizeSql(sql: string): SqlToken[] {
  const tokens: SqlToken[] = [];
  TOKEN.lastIndex = 0;
  for (let m = TOKEN.exec(sql); m !== null; m = TOKEN.exec(sql)) {
    const [text, comment, str, quoted, num, word, space] = m;
    if (comment !== undefined) tokens.push({ type: 'comment', text });
    else if (str !== undefined) tokens.push({ type: 'string', text });
    else if (quoted !== undefined) tokens.push({ type: 'identifier', text });
    else if (num !== undefined) tokens.push({ type: 'number', text });
    else if (word !== undefined) {
      const next = sql.slice(TOKEN.lastIndex).match(/^\s*\(/);
      if (KEYWORDS.has(word.toLowerCase()) && !next) tokens.push({ type: 'keyword', text });
      else if (next)
        tokens.push({ type: KEYWORDS.has(word.toLowerCase()) ? 'keyword' : 'function', text });
      else tokens.push({ type: 'identifier', text });
    } else if (space !== undefined) tokens.push({ type: 'space', text });
    else tokens.push({ type: 'punct', text });
    if (m[0] === '') TOKEN.lastIndex += 1;
  }
  return tokens;
}
