/** Small 3D helpers for the harness graph: rotation, perspective projection and Bézier curves. */

export interface Vec3 {
  x: number;
  y: number;
  z: number;
}

export interface Projected {
  /** Screen x in CSS pixels. */
  x: number;
  /** Screen y in CSS pixels. */
  y: number;
  /** Perspective scale: 1 at the focal plane, smaller when farther away. */
  scale: number;
  /** Camera-space depth; larger is farther. */
  depth: number;
}

export interface Camera {
  width: number;
  height: number;
  /** Distance from the camera to the focal plane, in world units. */
  distance: number;
  /** World units to pixels at the focal plane. */
  zoom: number;
  offsetX?: number;
  offsetY?: number;
}

export function rotateY(v: Vec3, angle: number): Vec3 {
  const c = Math.cos(angle);
  const s = Math.sin(angle);
  return { x: v.x * c + v.z * s, y: v.y, z: -v.x * s + v.z * c };
}

export function rotateX(v: Vec3, angle: number): Vec3 {
  const c = Math.cos(angle);
  const s = Math.sin(angle);
  return { x: v.x, y: v.y * c - v.z * s, z: v.y * s + v.z * c };
}

/** Rotate by yaw (around Y) then pitch (around X). */
export function rotate(v: Vec3, yaw: number, pitch: number): Vec3 {
  return rotateX(rotateY(v, yaw), pitch);
}

/** Perspective-project a point that is already in camera orientation. */
export function project(v: Vec3, cam: Camera): Projected {
  const depth = cam.distance + v.z;
  const scale = cam.distance / Math.max(depth, 1);
  return {
    x: cam.width / 2 + (cam.offsetX ?? 0) + v.x * scale * cam.zoom,
    y: cam.height / 2 + (cam.offsetY ?? 0) + v.y * scale * cam.zoom,
    scale,
    depth,
  };
}

export function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

export function clamp(v: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, v));
}

/** A point on a cubic Bézier curve at t in [0, 1]. */
export function cubicBezier(p0: Vec3, p1: Vec3, p2: Vec3, p3: Vec3, t: number): Vec3 {
  const u = 1 - t;
  const a = u * u * u;
  const b = 3 * u * u * t;
  const c = 3 * u * t * t;
  const d = t * t * t;
  return {
    x: a * p0.x + b * p1.x + c * p2.x + d * p3.x,
    y: a * p0.y + b * p1.y + c * p2.y + d * p3.y,
    z: a * p0.z + b * p1.z + c * p2.z + d * p3.z,
  };
}

/** A point on a quadratic Bézier curve at t in [0, 1]. */
export function quadBezier(p0: Vec3, p1: Vec3, p2: Vec3, t: number): Vec3 {
  const u = 1 - t;
  return {
    x: u * u * p0.x + 2 * u * t * p1.x + t * t * p2.x,
    y: u * u * p0.y + 2 * u * t * p1.y + t * t * p2.y,
    z: u * u * p0.z + 2 * u * t * p1.z + t * t * p2.z,
  };
}
