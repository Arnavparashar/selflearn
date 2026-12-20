import { afterEach, describe, expect, it, vi } from 'vitest';
import { makeIndex, makeRunDetail } from '../test/fixture';
import { clearRunCache, loadIndex, loadRun, parseIndex, parseRun, SnapshotError } from './data';

function stubFetch(handler: (url: string) => Response | Promise<Response>) {
  const mock = vi.fn((url: string) => Promise.resolve(handler(url)));
  vi.stubGlobal('fetch', mock);
  return mock;
}

afterEach(() => {
  clearRunCache();
});

describe('parseIndex', () => {
  it('returns a valid snapshot', () => {
    expect(parseIndex(makeIndex()).batches).toHaveLength(3);
  });

  it('reports a different schema version before anything else', () => {
    const fn = () => parseIndex({ ...makeIndex(), schema_version: 2 });
    expect(fn).toThrow(SnapshotError);
    try {
      fn();
    } catch (e) {
      expect((e as SnapshotError).kind).toBe('version');
      expect((e as SnapshotError).message).toContain('version 2');
    }
  });

  it('reports a missing version', () => {
    expect(() => parseIndex({})).toThrow(/version undefined/);
    expect(() => parseIndex(null)).toThrow(SnapshotError);
  });

  it('lists the paths that do not match the shape', () => {
    try {
      parseIndex({ ...makeIndex(), runs: 'nope' });
      expect.unreachable();
    } catch (e) {
      const err = e as SnapshotError;
      expect(err.kind).toBe('schema');
      expect(err.detail).toContain('runs');
    }
  });
});

describe('parseRun', () => {
  it('accepts a run and rejects a broken one', () => {
    expect(parseRun(makeRunDetail()).steps_detail).toHaveLength(4);
    expect(() => parseRun({ run_id: 'x' })).toThrow(SnapshotError);
  });
});

describe('loadIndex', () => {
  it('loads and validates index.json', async () => {
    const fetchMock = stubFetch(() => new Response(JSON.stringify(makeIndex())));
    const index = await loadIndex();
    expect(index.tasks).toHaveLength(4);
    expect(fetchMock.mock.calls[0]?.[0]).toMatch(/data\/index\.json$/);
  });

  it('reports an HTTP error with a hint to export again', async () => {
    stubFetch(() => new Response('nope', { status: 404 }));
    await expect(loadIndex()).rejects.toMatchObject({
      kind: 'network',
      detail: expect.stringContaining('export-dashboard'),
    });
  });

  it('reports a network failure', async () => {
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('offline')));
    await expect(loadIndex()).rejects.toMatchObject({ kind: 'network' });
  });

  it('reports text that is not JSON', async () => {
    stubFetch(() => new Response('<html>'));
    await expect(loadIndex()).rejects.toMatchObject({ kind: 'schema' });
  });
});

describe('loadRun', () => {
  it('fetches a run once and reuses the result', async () => {
    const fetchMock = stubFetch(() => new Response(JSON.stringify(makeRunDetail())));
    const [a, b] = await Promise.all([loadRun('run_b2_t2'), loadRun('run_b2_t2')]);
    expect(a.run_id).toBe(b.run_id);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('does not cache a failure', async () => {
    const fetchMock = stubFetch(() => new Response('x', { status: 500 }));
    await expect(loadRun('run_x')).rejects.toBeInstanceOf(SnapshotError);
    await expect(loadRun('run_x')).rejects.toBeInstanceOf(SnapshotError);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
