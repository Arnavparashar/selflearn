import { clamp, type Vec3 } from '../../lib/projection';
import type { Stage } from '../../schema/snapshot';

export type EdgeKind = 'handoff' | 'tool' | 'verdict';
export type NodeState = 'active' | 'idle' | 'planned';

export interface SceneNode {
  id: string;
  name: string;
  built: boolean;
  state: NodeState;
  milestone: string | null;
  world: Vec3;
}

export interface SceneEdge {
  from: string;
  to: string;
  kind: EdgeKind;
  /** Particles flow only when both ends are built. */
  flows: boolean;
  /** Cubic Bézier control points in world space (the end points are the nodes). */
  c1: Vec3;
  c2: Vec3;
}

export interface Scene {
  nodes: SceneNode[];
  edges: SceneEdge[];
}

/** Stage pairs joined by an edge, with the kind of thing that moves along it. */
const LINKS: readonly { from: string; to: string; kind: EdgeKind }[] = [
  { from: 'retrieve', to: 'hunt', kind: 'handoff' },
  { from: 'hunt', to: 'verify', kind: 'tool' },
  { from: 'verify', to: 'diagnose', kind: 'verdict' },
  { from: 'diagnose', to: 'cluster', kind: 'handoff' },
  { from: 'cluster', to: 'reflect', kind: 'handoff' },
  { from: 'reflect', to: 'gate1', kind: 'handoff' },
  { from: 'gate1', to: 'gate2', kind: 'verdict' },
  { from: 'gate2', to: 'memory', kind: 'verdict' },
  { from: 'memory', to: 'retrieve', kind: 'handoff' },
];

const HUNT_STAGES = new Set(['hunt', 'verify']);

/** Ring size in world units. A compact (phone) ring is rounder so it fills a narrow card. */
export function ringRadii(compact: boolean): { rx: number; ry: number; rz: number } {
  return compact ? { rx: 400, ry: 330, rz: 150 } : { rx: 400, ry: 185, rz: 170 };
}

/**
 * A point on the ring for angle `theta` (radians). The ring is an ellipse tilted in depth, with a
 * small saddle twist so it reads as 3D rather than a flat oval. Screen y points down, so a
 * positive angle is the upper half and the stages run clockwise over the top.
 */
export function ringPoint(theta: number, compact: boolean): Vec3 {
  const { rx, ry, rz } = ringRadii(compact);
  return {
    x: Math.cos(theta) * rx,
    y: -Math.sin(theta) * ry + Math.sin(2 * theta) * 16,
    z: Math.sin(theta) * rz,
  };
}

/** Angle of stage `i` of `n`: the first stage sits at the left, then clockwise over the top. */
export function stageAngle(i: number, n: number): number {
  return Math.PI - (i * 2 * Math.PI) / n;
}

/** Velocity of the ring at `theta`, by central difference. */
function ringTangent(theta: number, compact: boolean): Vec3 {
  const e = 1e-3;
  const a = ringPoint(theta - e, compact);
  const b = ringPoint(theta + e, compact);
  return { x: (b.x - a.x) / (2 * e), y: (b.y - a.y) / (2 * e), z: (b.z - a.z) / (2 * e) };
}

function nodeState(stage: Stage, hasRuns: boolean): NodeState {
  if (stage.status === 'planned') return 'planned';
  return hasRuns && HUNT_STAGES.has(stage.id) ? 'active' : 'idle';
}

/**
 * Lay the stages out around the ring and join consecutive stages with Bézier edges that follow
 * the ring. The last edge (memory store back to retrieve memory) closes the loop.
 */
export function buildScene(stages: readonly Stage[], hasRuns: boolean, compact = false): Scene {
  const n = stages.length;
  const nodes = stages.map<SceneNode>((s, i) => ({
    id: s.id,
    name: s.name,
    built: s.status === 'built',
    state: nodeState(s, hasRuns),
    milestone: s.milestone,
    world: ringPoint(stageAngle(i, n), compact),
  }));
  const index = new Map(stages.map((s, i) => [s.id, i]));
  const byId = new Map(nodes.map((node) => [node.id, node]));
  const dTheta = (-2 * Math.PI) / Math.max(n, 1);
  // The standard Bézier approximation of a circular arc, applied to the ring's tangents.
  const k = (4 / 3) * Math.tan(dTheta / 4);
  const edges: SceneEdge[] = [];
  for (const link of LINKS) {
    const a = byId.get(link.from);
    const b = byId.get(link.to);
    const ia = index.get(link.from);
    if (!a || !b || ia === undefined) continue;
    const ta = stageAngle(ia, n);
    const tb = ta + dTheta;
    const va = ringTangent(ta, compact);
    const vb = ringTangent(tb, compact);
    edges.push({
      ...link,
      flows: a.built && b.built,
      c1: { x: a.world.x + va.x * k, y: a.world.y + va.y * k, z: a.world.z + va.z * k },
      c2: { x: b.world.x - vb.x * k, y: b.world.y - vb.y * k, z: b.world.z - vb.z * k },
    });
  }
  return { nodes, edges };
}

/** How many particles ride each flowing edge. More runs in the batch means a denser flow. */
export function particleCount(runs: number): number {
  if (runs <= 0) return 0;
  return clamp(Math.round(2 + Math.log2(1 + runs) * 1.3), 3, 14);
}

export interface Particle {
  edge: number;
  t: number;
  speed: number;
}

/** Seeded generator (mulberry32), so the scene looks the same on every load. */
export function seeded(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Create the particles for every flowing edge, spread along the edge. */
export function makeParticles(scene: Scene, perEdge: number): Particle[] {
  const rand = seeded(7);
  const out: Particle[] = [];
  scene.edges.forEach((edge, i) => {
    if (!edge.flows) return;
    for (let k = 0; k < perEdge; k++) {
      out.push({ edge: i, t: (k + rand() * 0.8) / perEdge, speed: 0.07 + rand() * 0.07 });
    }
  });
  return out;
}

export interface Dust {
  pos: Vec3;
  size: number;
  drift: number;
  phase: number;
}

/** Faint star dust for the card background. */
export function makeDust(count = 90): Dust[] {
  const rand = seeded(42);
  return Array.from({ length: count }, () => ({
    pos: { x: (rand() - 0.5) * 1500, y: (rand() - 0.5) * 760, z: (rand() - 0.5) * 700 },
    size: 0.6 + rand() * 1.3,
    drift: 6 + rand() * 12,
    phase: rand() * Math.PI * 2,
  }));
}
