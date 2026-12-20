import { describe, expect, it } from 'vitest';
import { makeIndex } from '../../test/fixture';
import { separate } from './chipLayout';
import {
  buildScene,
  makeDust,
  makeParticles,
  particleCount,
  ringPoint,
  seeded,
  stageAngle,
} from './graphScene';

const stages = makeIndex().harness;

describe('buildScene', () => {
  const scene = buildScene(stages, true);

  it('has one node per stage and a closed loop of edges', () => {
    expect(scene.nodes.map((n) => n.id)).toEqual(stages.map((s) => s.id));
    expect(scene.edges).toHaveLength(9);
    const last = scene.edges[scene.edges.length - 1];
    expect(last).toMatchObject({ from: 'memory', to: 'retrieve' });
  });

  it('marks planned stages as planned and active only the stages that ran', () => {
    const state = Object.fromEntries(scene.nodes.map((n) => [n.id, n.state]));
    expect(state).toMatchObject({
      retrieve: 'idle',
      hunt: 'active',
      verify: 'active',
      diagnose: 'planned',
      gate1: 'idle',
      gate2: 'planned',
      memory: 'idle',
    });
    expect(buildScene(stages, false).nodes.find((n) => n.id === 'hunt')?.state).toBe('idle');
  });

  it('lets particles flow only on edges whose two ends are both built', () => {
    const byId = new Map(scene.nodes.map((n) => [n.id, n]));
    for (const edge of scene.edges) {
      const both = byId.get(edge.from)?.built === true && byId.get(edge.to)?.built === true;
      expect(edge.flows).toBe(both);
    }
    expect(scene.edges.filter((e) => e.flows).map((e) => `${e.from}>${e.to}`)).toEqual([
      'retrieve>hunt',
      'hunt>verify',
      'memory>retrieve',
    ]);
  });

  it('puts the first stage at the left of the ring', () => {
    expect(stageAngle(0, 9)).toBeCloseTo(Math.PI);
    const first = scene.nodes[0];
    expect(first?.world.x).toBeCloseTo(-400, 5);
  });

  it('draws a rounder ring when compact', () => {
    const wide = ringPoint(Math.PI / 2, false);
    const round = ringPoint(Math.PI / 2, true);
    expect(Math.abs(round.y)).toBeGreaterThan(Math.abs(wide.y));
  });

  it('starts each edge at its source node and ends it near its target', () => {
    const edge = scene.edges[0];
    const from = scene.nodes[0];
    const to = scene.nodes[1];
    if (!edge || !from || !to) throw new Error('missing scene parts');
    // The control points lead away from the source and into the target along the ring.
    expect(Math.hypot(edge.c1.x - from.world.x, edge.c1.y - from.world.y)).toBeGreaterThan(1);
    expect(Math.hypot(edge.c2.x - to.world.x, edge.c2.y - to.world.y)).toBeGreaterThan(1);
  });
});

describe('particles and dust', () => {
  it('scales the particle count with the number of runs, within bounds', () => {
    expect(particleCount(0)).toBe(0);
    expect(particleCount(1)).toBe(3);
    expect(particleCount(40)).toBeGreaterThan(particleCount(5));
    expect(particleCount(10_000_000)).toBe(14);
  });

  it('creates particles only on flowing edges, spread along them', () => {
    const scene = buildScene(stages, true);
    const particles = makeParticles(scene, 6);
    expect(particles).toHaveLength(18);
    for (const p of particles) {
      expect(scene.edges[p.edge]?.flows).toBe(true);
      expect(p.t).toBeGreaterThanOrEqual(0);
      expect(p.t).toBeLessThan(1);
    }
    expect(makeParticles(scene, 0)).toEqual([]);
  });

  it('is repeatable: the same seed gives the same sequence', () => {
    const a = seeded(1);
    const b = seeded(1);
    expect([a(), a(), a()]).toEqual([b(), b(), b()]);
    expect(makeDust(10)).toEqual(makeDust(10));
    expect(makeDust(10)).toHaveLength(10);
  });
});

describe('separate (label collision)', () => {
  it('leaves boxes that do not overlap alone', () => {
    const boxes = [
      { x: 0, y: 0, w: 50, h: 20 },
      { x: 100, y: 0, w: 50, h: 20 },
    ];
    expect(separate(boxes)).toEqual(boxes);
  });

  it('moves overlapping boxes apart vertically when they overlap more across than down', () => {
    const [a, b] = separate([
      { x: 0, y: 0, w: 100, h: 40 },
      { x: 10, y: 30, w: 100, h: 40 },
    ]);
    if (!a || !b) throw new Error('lost a box');
    expect(b.y - (a.y + a.h)).toBeGreaterThanOrEqual(0);
  });

  it('moves them apart sideways when the overlap is mostly vertical', () => {
    const [a, b] = separate([
      { x: 0, y: 0, w: 100, h: 40 },
      { x: 90, y: 2, w: 100, h: 40 },
    ]);
    if (!a || !b) throw new Error('lost a box');
    expect(b.x - (a.x + a.w)).toBeGreaterThanOrEqual(0);
  });

  it('does not change the input', () => {
    const input = [
      { x: 0, y: 0, w: 10, h: 10 },
      { x: 1, y: 1, w: 10, h: 10 },
    ];
    separate(input);
    expect(input[1]).toEqual({ x: 1, y: 1, w: 10, h: 10 });
  });
});
