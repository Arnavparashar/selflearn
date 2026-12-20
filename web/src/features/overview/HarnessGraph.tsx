import { useEffect, useMemo, useRef, useState } from 'react';
import { clamp, type Camera } from '../../lib/projection';
import type { Stage } from '../../schema/snapshot';
import { layoutChips } from './chipLayout';
import { readPalette, renderFrame } from './graphDraw';
import {
  buildScene,
  makeDust,
  makeParticles,
  particleCount,
  type Particle,
  type Scene,
} from './graphScene';
import { BASE_PITCH, COMPACT_WIDTH, createView, reducedMotion } from './graphView';
import { StageChips } from './StageChips';
import { useGraphPointer } from './useGraphPointer';

interface Props {
  stages: readonly Stage[];
  /** Finished runs in the active batch. More runs means a denser particle flow. */
  runCount: number;
  selectedId: string | null;
  onSelect: (id: string) => void;
}

/**
 * The harness graph: stages as glowing orbs on a tilted, slowly swaying 3D ring, joined by curved
 * edges that carry particles. The canvas draws the orbs, edges and dust; the labels are real
 * buttons (see `StageChips`) moved into place each frame, so they stay crisp and keyboard-reachable.
 *
 * Drag to rotate, hover a stage to light up its edges, click (or press Enter) to select it.
 * It pauses when the tab is hidden and stops moving when the system asks for reduced motion.
 */
export function HarnessGraph({ stages, runCount, selectedId, onSelect }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const chipRefs = useRef(new Map<string, HTMLButtonElement>());
  const [compact, setCompact] = useState(false);
  const scene = useMemo<Scene>(
    () => buildScene(stages, runCount > 0, compact),
    [stages, runCount, compact],
  );
  const dust = useMemo(() => makeDust(), []);
  const perEdge = particleCount(runCount);
  const particles = useMemo<Particle[]>(() => makeParticles(scene, perEdge), [scene, perEdge]);
  const view = useRef(createView(selectedId));
  const invalidate = useRef<() => void>(() => undefined);
  const pointer = useGraphPointer({ view, wrap: wrapRef, invalidate, onSelect });

  useEffect(() => {
    view.current.selected = selectedId;
    invalidate.current();
  }, [selectedId]);

  useEffect(() => {
    const wrap = wrapRef.current;
    const canvas = canvasRef.current;
    if (!wrap || !canvas) return;
    const ctx = canvas.getContext('2d');
    const v = view.current;
    const palette = readPalette(wrap);
    const reduced = reducedMotion();
    let raf = 0;
    let last = performance.now();

    const resize = () => {
      const rect = wrap.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      v.w = rect.width;
      v.h = rect.height;
      canvas.width = Math.max(1, Math.round(rect.width * dpr));
      canvas.height = Math.max(1, Math.round(rect.height * dpr));
      wrap.dataset['compact'] = rect.width < COMPACT_WIDTH ? 'true' : 'false';
      setCompact(rect.width < COMPACT_WIDTH);
      ctx?.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const camera = (): Camera => {
      const small = v.w < COMPACT_WIDTH;
      // Fit the ring's half width (400 world units, about 1.1x larger up close) into the card.
      const margin = small ? 26 : 46;
      const zoom = Math.max(0.3, (v.w / 2 - margin) / 400 / 1.1);
      return {
        width: v.w,
        height: v.h,
        distance: 900,
        zoom,
        offsetX: 0,
        offsetY: small ? v.h * 0.02 : v.h * 0.03,
      };
    };

    const placeChips = () => {
      const chips = v.nodes.map(({ node }) => chipRefs.current.get(node.id));
      const sizes = chips.map((c) => ({ w: c?.offsetWidth ?? 0, h: c?.offsetHeight ?? 0 }));
      const boxes = layoutChips(v.nodes, sizes, v.w < COMPACT_WIDTH);
      v.nodes.forEach(({ node, p }, i) => {
        const chip = chips[i];
        const box = boxes[i];
        if (!chip || !box) return;
        chip.style.transform = `translate3d(${box.x.toFixed(1)}px, ${box.y.toFixed(1)}px, 0)`;
        chip.style.opacity = String(
          clamp(1.25 - (p.depth - 760) / 700, 0.72, 1) * (v.hover && v.hover !== node.id ? 0.6 : 1),
        );
        chip.style.zIndex = String(Math.max(1, Math.round(2000 - p.depth)));
      });
    };

    const draw = () => {
      if (!ctx || v.w === 0) return;
      const auto = reduced ? 0 : Math.sin(v.time * 0.13) * 0.2;
      v.nodes = renderFrame({
        ctx,
        cam: camera(),
        yaw: auto + v.dragYaw,
        pitch: BASE_PITCH + v.dragPitch,
        time: reduced ? 0 : v.time,
        scene,
        particles,
        dust,
        palette,
        hoverId: v.hover,
        selectedId: v.selected,
      });
      placeChips();
    };

    const tick = (now: number) => {
      raf = requestAnimationFrame(tick);
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      v.time += dt;
      if (!v.dragging) {
        const ease = Math.exp(-dt * 0.9);
        v.dragYaw *= ease;
        v.dragPitch *= ease;
      }
      for (const p of particles) p.t = (p.t + p.speed * dt) % 1;
      draw();
    };

    const start = () => {
      cancelAnimationFrame(raf);
      last = performance.now();
      if (!reduced && !document.hidden) raf = requestAnimationFrame(tick);
      else draw();
    };

    invalidate.current = () => {
      if (reduced || document.hidden) draw();
    };
    const observer = new ResizeObserver(() => {
      resize();
      draw();
    });
    observer.observe(wrap);
    const onVisibility = () => {
      start();
    };
    document.addEventListener('visibilitychange', onVisibility);
    resize();
    start();
    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
      document.removeEventListener('visibilitychange', onVisibility);
      invalidate.current = () => undefined;
    };
  }, [scene, particles, dust]);

  return (
    <div
      ref={wrapRef}
      className="group/graph absolute inset-0 isolate touch-pan-y select-none"
      style={{ cursor: 'grab' }}
      onPointerDown={pointer.onPointerDown}
      onPointerMove={pointer.onPointerMove}
      onPointerUp={pointer.onPointerUp}
      onPointerCancel={pointer.onPointerUp}
      onPointerLeave={pointer.onPointerLeave}
    >
      <canvas ref={canvasRef} aria-hidden className="absolute inset-0 size-full" />
      <StageChips
        nodes={scene.nodes}
        selectedId={selectedId}
        onSelect={onSelect}
        onHover={pointer.setHover}
        register={(id, el) => {
          if (el) chipRefs.current.set(id, el);
          else chipRefs.current.delete(id);
        }}
      />
    </div>
  );
}
