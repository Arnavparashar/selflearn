import {
  cubicBezier,
  project,
  rotate,
  type Camera,
  type Projected,
  type Vec3,
} from '../../lib/projection';
import type { Dust, EdgeKind, Particle, Scene, SceneEdge, SceneNode } from './graphScene';

export type Rgb = readonly [number, number, number];

export interface Palette {
  edge: Record<EdgeKind, Rgb>;
  runtime: Rgb;
  improve: Rgb;
  selected: Rgb;
  planned: Rgb;
  /** Near-white used for particle cores and star dust. */
  light: Rgb;
}

/** Parse "#rrggbb" or "rgb(r, g, b)" into numbers. Falls back to a neutral gray. */
export function parseColor(text: string): Rgb {
  const t = text.trim();
  const hex = /^#([0-9a-f]{6})$/i.exec(t);
  if (hex?.[1]) {
    const n = parseInt(hex[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  const rgb = /rgba?\((\d+)[ ,]+(\d+)[ ,]+(\d+)/.exec(t);
  if (rgb?.[1] && rgb[2] && rgb[3]) return [Number(rgb[1]), Number(rgb[2]), Number(rgb[3])];
  return [160, 165, 180];
}

/** Read the graph colours from the design tokens on `el`, so the canvas follows the theme. */
export function readPalette(el: Element): Palette {
  const css = getComputedStyle(el);
  const get = (name: string) => parseColor(css.getPropertyValue(name));
  return {
    edge: {
      handoff: get('--edge-handoff'),
      tool: get('--edge-tool'),
      verdict: get('--edge-verdict'),
    },
    runtime: get('--cyan'),
    improve: get('--accent'),
    selected: get('--orange'),
    planned: get('--muted'),
    light: get('--text'),
  };
}

const rgba = (c: Rgb, a: number): string =>
  `rgba(${String(c[0])},${String(c[1])},${String(c[2])},${String(a)})`;

export interface ProjectedNode {
  node: SceneNode;
  p: Projected;
}

export interface Frame {
  ctx: CanvasRenderingContext2D;
  cam: Camera;
  yaw: number;
  pitch: number;
  time: number;
  scene: Scene;
  particles: readonly Particle[];
  dust: readonly Dust[];
  palette: Palette;
  hoverId: string | null;
  selectedId: string | null;
}

const CURVE_STEPS = 34;

function place(frame: Frame, v: Vec3): Projected {
  return project(rotate(v, frame.yaw, frame.pitch), frame.cam);
}

function edgePoint(
  frame: Frame,
  edge: SceneEdge,
  a: SceneNode,
  b: SceneNode,
  t: number,
): Projected {
  return place(frame, cubicBezier(a.world, edge.c1, edge.c2, b.world, t));
}

function drawDust(frame: Frame): void {
  const { ctx, dust, time } = frame;
  for (const d of dust) {
    const v = { ...d.pos, y: d.pos.y + Math.sin(time * 0.25 + d.phase) * d.drift };
    const p = place(frame, v);
    const fade = Math.min(1, Math.max(0.12, 1.25 - (p.depth - 500) / 900));
    ctx.fillStyle = rgba(frame.palette.light, 0.1 + 0.32 * fade);
    const s = d.size * p.scale;
    ctx.fillRect(p.x, p.y, s, s);
  }
}

function drawEdges(frame: Frame, nodes: Map<string, SceneNode>): void {
  const { ctx, scene, palette, hoverId } = frame;
  for (const edge of scene.edges) {
    const a = nodes.get(edge.from);
    const b = nodes.get(edge.to);
    if (!a || !b) continue;
    const linked = hoverId === null || edge.from === hoverId || edge.to === hoverId;
    const pts = Array.from({ length: CURVE_STEPS + 1 }, (_, i) =>
      edgePoint(frame, edge, a, b, i / CURVE_STEPS),
    );
    ctx.beginPath();
    pts.forEach((p, i) => {
      if (i === 0) ctx.moveTo(p.x, p.y);
      else ctx.lineTo(p.x, p.y);
    });
    if (edge.flows) {
      const color = palette.edge[edge.kind];
      ctx.globalCompositeOperation = 'lighter';
      ctx.setLineDash([]);
      ctx.strokeStyle = rgba(color, linked ? 0.1 : 0.03);
      ctx.lineWidth = 7;
      ctx.stroke();
      ctx.strokeStyle = rgba(color, linked ? 0.62 : 0.2);
      ctx.lineWidth = hoverId !== null && linked ? 2 : 1.4;
      ctx.stroke();
      ctx.globalCompositeOperation = 'source-over';
    } else {
      ctx.setLineDash([3, 6]);
      ctx.strokeStyle = rgba(palette.planned, linked ? 0.3 : 0.1);
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.setLineDash([]);
    }
  }
}

function drawParticles(frame: Frame, nodes: Map<string, SceneNode>): void {
  const { ctx, scene, particles, palette } = frame;
  ctx.globalCompositeOperation = 'lighter';
  for (const particle of particles) {
    const edge = scene.edges[particle.edge];
    if (!edge) continue;
    const a = nodes.get(edge.from);
    const b = nodes.get(edge.to);
    if (!a || !b) continue;
    const p = edgePoint(frame, edge, a, b, particle.t);
    const color = palette.edge[edge.kind];
    const r = 3.6 * p.scale;
    const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r * 2.6);
    g.addColorStop(0, rgba(palette.light, 0.95));
    g.addColorStop(0.3, rgba(color, 0.7));
    g.addColorStop(1, rgba(color, 0));
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(p.x, p.y, r * 2.6, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.globalCompositeOperation = 'source-over';
}

const RUNTIME_STAGES = new Set(['retrieve', 'hunt', 'verify']);

function drawNode(frame: Frame, item: ProjectedNode): void {
  const { ctx, palette, time, hoverId, selectedId } = frame;
  const { node, p } = item;
  const hovered = hoverId === node.id;
  const selected = selectedId === node.id;
  const dim = hoverId !== null && !hovered ? 0.55 : 1;
  const r = (hovered || selected ? 10.5 : 8.5) * p.scale;

  if (!node.built) {
    ctx.setLineDash([3, 3]);
    ctx.strokeStyle = rgba(palette.planned, (hovered ? 0.8 : 0.42) * dim);
    ctx.lineWidth = 1.25;
    ctx.beginPath();
    ctx.arc(p.x, p.y, r * 1.35, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = rgba(palette.planned, 0.06 * dim);
    ctx.fill();
  } else {
    const color = RUNTIME_STAGES.has(node.id) ? palette.runtime : palette.improve;
    const pulse = node.state === 'active' ? 1 + 0.14 * Math.sin(time * 2.1) : 1;
    ctx.globalCompositeOperation = 'lighter';
    const halo = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r * 5.2 * pulse);
    halo.addColorStop(0, rgba(color, 0.5 * dim));
    halo.addColorStop(0.35, rgba(color, 0.16 * dim));
    halo.addColorStop(1, rgba(color, 0));
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(p.x, p.y, r * 5.2 * pulse, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalCompositeOperation = 'source-over';

    const core = ctx.createRadialGradient(p.x - r * 0.3, p.y - r * 0.35, 0, p.x, p.y, r);
    core.addColorStop(0, rgba(palette.light, 0.98));
    core.addColorStop(0.45, rgba(color, 0.96 * dim));
    core.addColorStop(1, rgba(color, 0.55 * dim));
    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
    ctx.fill();

    ctx.strokeStyle = rgba(color, 0.55 * dim);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(p.x, p.y, r * 1.75, 0, Math.PI * 2);
    ctx.stroke();
  }
  if (selected) {
    ctx.strokeStyle = rgba(palette.selected, 0.9);
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.arc(p.x, p.y, r * 2.35, 0, Math.PI * 2);
    ctx.stroke();
  }
}

/**
 * Draw one frame of the harness graph and return where each node landed on screen, so the caller
 * can position labels and test pointer hits.
 */
export function renderFrame(frame: Frame): ProjectedNode[] {
  const { ctx, cam, scene } = frame;
  ctx.clearRect(0, 0, cam.width, cam.height);
  const byId = new Map(scene.nodes.map((n) => [n.id, n]));
  drawDust(frame);
  drawEdges(frame, byId);
  drawParticles(frame, byId);
  const placed = scene.nodes.map<ProjectedNode>((node) => ({ node, p: place(frame, node.world) }));
  [...placed]
    .sort((x, y) => y.p.depth - x.p.depth)
    .forEach((item) => {
      drawNode(frame, item);
    });
  return placed;
}

/** The node whose centre is within `radius` pixels of (x, y), nearest first. */
export function hitTest(
  nodes: readonly ProjectedNode[],
  x: number,
  y: number,
  radius = 30,
): string | null {
  let best: { id: string; d: number } | null = null;
  for (const { node, p } of nodes) {
    const d = Math.hypot(p.x - x, p.y - y);
    if (d <= radius * p.scale && (best === null || d < best.d)) best = { id: node.id, d };
  }
  return best?.id ?? null;
}
