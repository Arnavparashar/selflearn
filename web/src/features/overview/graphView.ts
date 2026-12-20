import type { ProjectedNode } from './graphDraw';

/** The mutable state of the harness graph. It lives in a ref: it changes every frame. */
export interface View {
  w: number;
  h: number;
  time: number;
  dragYaw: number;
  dragPitch: number;
  dragging: boolean;
  moved: number;
  lastX: number;
  lastY: number;
  hover: string | null;
  selected: string | null;
  nodes: ProjectedNode[];
}

/** Camera pitch when the graph is at rest, in radians. */
export const BASE_PITCH = -0.2;
/** Below this card width the graph switches to icon-only labels and a rounder ring. */
export const COMPACT_WIDTH = 640;

/** A fresh view. `time` starts a little in so the ring is already tilted on first paint. */
export function createView(selected: string | null): View {
  return {
    w: 0,
    h: 0,
    time: 1.4,
    dragYaw: 0,
    dragPitch: 0,
    dragging: false,
    moved: 0,
    lastX: 0,
    lastY: 0,
    hover: null,
    selected,
    nodes: [],
  };
}

export function reducedMotion(): boolean {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}
