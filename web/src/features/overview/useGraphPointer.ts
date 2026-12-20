import type { PointerEvent as ReactPointerEvent, RefObject } from 'react';
import { clamp } from '../../lib/projection';
import { hitTest } from './graphDraw';
import type { View } from './graphView';

interface Options {
  view: RefObject<View>;
  wrap: RefObject<HTMLDivElement | null>;
  /** Redraw now (used when the animation loop is not running). */
  invalidate: RefObject<() => void>;
  onSelect: (id: string) => void;
}

/**
 * Pointer handling for the harness graph: drag to rotate, hover to highlight a stage, and a click
 * (a press that barely moved) to select it.
 */
export function useGraphPointer({ view, wrap, invalidate, onSelect }: Options) {
  const setHover = (id: string | null) => {
    view.current.hover = id;
    if (wrap.current) wrap.current.style.cursor = id ? 'pointer' : 'grab';
    invalidate.current();
  };

  const local = (e: ReactPointerEvent) => {
    const rect = wrap.current?.getBoundingClientRect();
    return { x: e.clientX - (rect?.left ?? 0), y: e.clientY - (rect?.top ?? 0) };
  };

  const onPointerDown = (e: ReactPointerEvent) => {
    if ((e.target as HTMLElement).closest('button')) return;
    const v = view.current;
    v.dragging = true;
    v.moved = 0;
    v.lastX = e.clientX;
    v.lastY = e.clientY;
    e.currentTarget.setPointerCapture(e.pointerId);
    if (wrap.current) wrap.current.style.cursor = 'grabbing';
  };

  const onPointerMove = (e: ReactPointerEvent) => {
    const v = view.current;
    if (v.dragging) {
      const dx = e.clientX - v.lastX;
      const dy = e.clientY - v.lastY;
      v.moved += Math.abs(dx) + Math.abs(dy);
      v.lastX = e.clientX;
      v.lastY = e.clientY;
      v.dragYaw = clamp(v.dragYaw + dx * 0.006, -1.1, 1.1);
      v.dragPitch = clamp(v.dragPitch + dy * 0.004, -0.5, 0.5);
      invalidate.current();
      return;
    }
    const { x, y } = local(e);
    const hit = hitTest(v.nodes, x, y);
    if (hit !== v.hover) setHover(hit);
  };

  const onPointerUp = (e: ReactPointerEvent) => {
    const v = view.current;
    if (!v.dragging) return;
    v.dragging = false;
    if (v.moved < 4) {
      const { x, y } = local(e);
      const hit = hitTest(v.nodes, x, y);
      if (hit) onSelect(hit);
    }
    if (wrap.current) wrap.current.style.cursor = v.hover ? 'pointer' : 'grab';
  };

  const onPointerLeave = () => {
    if (!view.current.dragging) setHover(null);
  };

  return { setHover, onPointerDown, onPointerMove, onPointerUp, onPointerLeave };
}
