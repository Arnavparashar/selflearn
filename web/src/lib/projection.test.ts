import { describe, expect, it } from 'vitest';
import {
  clamp,
  cubicBezier,
  lerp,
  project,
  quadBezier,
  rotate,
  rotateX,
  rotateY,
  type Camera,
} from './projection';

const origin = { x: 0, y: 0, z: 0 };
const cam: Camera = { width: 800, height: 400, distance: 900, zoom: 1 };
const close = (a: number, b: number) => {
  expect(a).toBeCloseTo(b, 6);
};

describe('rotation', () => {
  it('turns a point a quarter turn around Y', () => {
    const p = rotateY({ x: 1, y: 0, z: 0 }, Math.PI / 2);
    close(p.x, 0);
    close(p.z, -1);
  });

  it('turns a point a quarter turn around X', () => {
    const p = rotateX({ x: 0, y: 1, z: 0 }, Math.PI / 2);
    close(p.y, 0);
    close(p.z, 1);
  });

  it('keeps the distance from the origin', () => {
    const p = rotate({ x: 3, y: 4, z: 12 }, 0.7, -0.4);
    close(Math.hypot(p.x, p.y, p.z), 13);
  });

  it('does nothing for a zero angle', () => {
    expect(rotate({ x: 1, y: 2, z: 3 }, 0, 0)).toEqual({ x: 1, y: 2, z: 3 });
  });
});

describe('project', () => {
  it('puts the origin at the centre of the view, at scale 1', () => {
    const p = project(origin, cam);
    expect(p).toMatchObject({ x: 400, y: 200, scale: 1, depth: 900 });
  });

  it('applies the offset and the zoom', () => {
    const p = project({ x: 10, y: -5, z: 0 }, { ...cam, zoom: 2, offsetX: 7, offsetY: -3 });
    expect(p.x).toBe(400 + 7 + 20);
    expect(p.y).toBe(200 - 3 - 10);
  });

  it('shrinks points that are farther away and grows points that are closer', () => {
    const far = project({ x: 100, y: 0, z: 300 }, cam);
    const near = project({ x: 100, y: 0, z: -300 }, cam);
    expect(far.scale).toBeLessThan(1);
    expect(near.scale).toBeGreaterThan(1);
    expect(far.x - 400).toBeLessThan(near.x - 400);
    expect(far.depth).toBeGreaterThan(near.depth);
  });

  it('does not divide by zero for a point at or behind the camera', () => {
    const p = project({ x: 1, y: 1, z: -2000 }, cam);
    expect(Number.isFinite(p.x)).toBe(true);
    expect(Number.isFinite(p.scale)).toBe(true);
  });
});

describe('curves and helpers', () => {
  const a = { x: 0, y: 0, z: 0 };
  const b = { x: 10, y: 20, z: 30 };
  const c = { x: 20, y: 20, z: 0 };
  const d = { x: 30, y: 0, z: -30 };

  it('starts and ends a cubic curve at its end points', () => {
    expect(cubicBezier(a, b, c, d, 0)).toEqual(a);
    expect(cubicBezier(a, b, c, d, 1)).toEqual(d);
  });

  it('passes through the expected midpoint of a cubic curve', () => {
    const m = cubicBezier(a, b, c, d, 0.5);
    close(m.x, 15);
    close(m.y, 15);
    close(m.z, 7.5);
  });

  it('quadratic curves hit their end points and midpoint', () => {
    expect(quadBezier(a, b, c, 0)).toEqual(a);
    expect(quadBezier(a, b, c, 1)).toEqual(c);
    const m = quadBezier(a, b, c, 0.5);
    close(m.x, 10);
    close(m.y, 15);
  });

  it('interpolates and clamps', () => {
    expect(lerp(10, 20, 0.25)).toBe(12.5);
    expect(clamp(5, 0, 3)).toBe(3);
    expect(clamp(-5, 0, 3)).toBe(0);
    expect(clamp(2, 0, 3)).toBe(2);
  });
});
