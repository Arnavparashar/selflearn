import {
  indexSchema,
  runDetailSchema,
  SCHEMA_VERSION,
  type Index,
  type RunDetail,
} from '../schema/snapshot';

export class SnapshotError extends Error {
  readonly kind: 'network' | 'version' | 'schema';
  readonly detail: string;

  constructor(kind: 'network' | 'version' | 'schema', message: string, detail = '') {
    super(message);
    this.name = 'SnapshotError';
    this.kind = kind;
    this.detail = detail;
  }
}

function dataUrl(path: string): string {
  return `${import.meta.env.BASE_URL}data/${path}`;
}

async function fetchJson(path: string): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(dataUrl(path));
  } catch (cause) {
    throw new SnapshotError('network', `Could not reach ${path}.`, String(cause));
  }
  if (!response.ok) {
    throw new SnapshotError(
      'network',
      `Could not load ${path} (HTTP ${String(response.status)}).`,
      'Run `python -m huntloop export-dashboard` and rebuild the site.',
    );
  }
  try {
    return await response.json();
  } catch (cause) {
    throw new SnapshotError('schema', `${path} is not valid JSON.`, String(cause));
  }
}

function describeIssues(error: {
  issues: readonly { path: PropertyKey[]; message: string }[];
}): string {
  return error.issues
    .slice(0, 5)
    .map((i) => `${i.path.map(String).join('.') || '(root)'}: ${i.message}`)
    .join('\n');
}

/** Check a parsed snapshot: the schema version first, then the full shape. */
export function parseIndex(raw: unknown): Index {
  const version =
    typeof raw === 'object' && raw !== null && 'schema_version' in raw
      ? (raw as { schema_version: unknown }).schema_version
      : undefined;
  if (version !== SCHEMA_VERSION) {
    throw new SnapshotError(
      'version',
      `This snapshot has schema version ${String(version)}, but this app reads version ${String(SCHEMA_VERSION)}.`,
      'Export the snapshot again with the matching HuntLoop version.',
    );
  }
  const parsed = indexSchema.safeParse(raw);
  if (!parsed.success) {
    throw new SnapshotError(
      'schema',
      'The snapshot does not match the expected shape.',
      describeIssues(parsed.error),
    );
  }
  return parsed.data;
}

export function parseRun(raw: unknown): RunDetail {
  const parsed = runDetailSchema.safeParse(raw);
  if (!parsed.success) {
    throw new SnapshotError(
      'schema',
      'A run file does not match the expected shape.',
      describeIssues(parsed.error),
    );
  }
  return parsed.data;
}

export async function loadIndex(): Promise<Index> {
  return parseIndex(await fetchJson('index.json'));
}

const runCache = new Map<string, Promise<RunDetail>>();

/** Load one run file, once; later calls reuse the result. */
export function loadRun(runId: string): Promise<RunDetail> {
  let pending = runCache.get(runId);
  if (!pending) {
    pending = fetchJson(`runs/${runId}.json`).then(parseRun);
    pending.catch(() => runCache.delete(runId));
    runCache.set(runId, pending);
  }
  return pending;
}

export function clearRunCache(): void {
  runCache.clear();
}
