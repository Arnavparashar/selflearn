import { clamp } from '../../lib/projection';
import type { ProjectedNode } from './graphDraw';

/** A label box by its top-left corner. */
export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

/**
 * Push overlapping boxes apart. Each overlapping pair moves along the axis with the smaller
 * overlap, half the distance each, plus `gap`. A few passes settle small clusters. Boxes that do
 * not overlap are returned unchanged.
 */
export function separate(boxes: readonly Box[], gap = 6, passes = 8): Box[] {
  const out = boxes.map((b) => ({ ...b }));
  for (let pass = 0; pass < passes; pass++) {
    let moved = false;
    for (let i = 0; i < out.length; i++) {
      for (let j = i + 1; j < out.length; j++) {
        const a = out[i];
        const b = out[j];
        if (!a || !b) continue;
        const dx = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
        const dy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
        if (dx <= 0 || dy <= 0) continue;
        moved = true;
        if (dy <= dx) {
          const push = (dy + gap) / 2;
          const dir = a.y + a.h / 2 <= b.y + b.h / 2 ? -1 : 1;
          a.y += dir * push;
          b.y -= dir * push;
        } else {
          const push = (dx + gap) / 2;
          const dir = a.x + a.w / 2 <= b.x + b.w / 2 ? -1 : 1;
          a.x += dir * push;
          b.x -= dir * push;
        }
      }
    }
    if (!moved) break;
  }
  return out;
}

/**
 * Where each label goes. On a wide card a label sits inside the ring, on the side of its node that
 * faces the centre; on a phone it is a small button centred on the node. Overlaps are separated.
 *
 * @param nodes Projected nodes for this frame.
 * @param sizes The measured size of each label, in the same order as `nodes`.
 * @param compact Whether the card is phone-sized.
 */
export function layoutChips(
  nodes: readonly ProjectedNode[],
  sizes: readonly { w: number; h: number }[],
  compact: boolean,
): Box[] {
  const xs = nodes.map((n) => n.p.x);
  const ys = nodes.map((n) => n.p.y);
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2;
  const cy = (Math.min(...ys) + Math.max(...ys)) / 2;
  const halfW = Math.max(1, (Math.max(...xs) - Math.min(...xs)) / 2);
  const halfH = Math.max(1, (Math.max(...ys) - Math.min(...ys)) / 2);
  const boxes = nodes.map(({ p }, i) => {
    const { w, h } = sizes[i] ?? { w: 0, h: 0 };
    if (compact) return { x: p.x - w / 2, y: p.y - h / 2, w, h };
    const ix = clamp((cx - p.x) / (halfW * 0.55), -1, 1);
    const iy = clamp((cy - p.y) / (halfH * 0.55), -1, 1);
    return {
      x: p.x + ix * 22 * p.scale + (-50 + 50 * ix) * (w / 100),
      y: p.y + iy * 20 * p.scale + (-50 + 50 * iy) * (h / 100),
      w,
      h,
    };
  });
  return compact ? boxes : separate(boxes);
}
