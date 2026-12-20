const int = new Intl.NumberFormat('en-US');

export function formatInt(n: number): string {
  return int.format(Math.round(n));
}

/** 21234 -> "21.2k", 1500000 -> "1.5M". */
export function formatCompact(n: number): string {
  const abs = Math.abs(n);
  if (abs >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (abs >= 10_000) return `${(n / 1000).toFixed(0)}k`;
  if (abs >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(Math.round(n));
}

/** 0.375 -> "37.5%". */
export function formatPct(rate: number, digits = 1): string {
  return `${(rate * 100).toFixed(digits)}%`;
}

/** Percentage points with a sign: 0.1 -> "+10.0 pts", -0.025 -> "-2.5 pts". */
export function formatPoints(delta: number): string {
  const pts = delta * 100;
  const sign = pts > 0 ? '+' : pts < 0 ? '-' : '';
  return `${sign}${Math.abs(pts).toFixed(1)} pts`;
}

/** 640 -> "640 ms", 18906 -> "18.9 s", 125000 -> "2m 05s". */
export function formatMs(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)} ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)} s`;
  return formatDuration(ms / 1000);
}

/** 2170 -> "36m 10s", 45 -> "45s", 3725 -> "1h 02m 05s". */
export function formatDuration(seconds: number): string {
  const whole = Math.round(seconds);
  const h = Math.floor(whole / 3600);
  const m = Math.floor((whole % 3600) / 60);
  const s = whole % 60;
  if (h > 0) return `${h}h ${String(m).padStart(2, '0')}m ${String(s).padStart(2, '0')}s`;
  if (m > 0) return `${m}m ${String(s).padStart(2, '0')}s`;
  return `${s}s`;
}

/** "run_af579146233c" -> "run_af5791". */
export function shortRunId(id: string): string {
  return id.length > 10 ? id.slice(0, 10) : id;
}

/** ISO text -> "2026-11-03 11:05 UTC" (UTC, so the output does not depend on the viewer). */
export function formatTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.toISOString().slice(0, 16).replace('T', ' ')} UTC`;
}

/** Seconds between two `YYYY-MM-DD HH:MM:SS.fff` log timestamps (0 when either is missing). */
export function spanSeconds(start: string | null, end: string | null): number {
  if (!start || !end) return 0;
  const a = Date.parse(start.replace(' ', 'T') + 'Z');
  const b = Date.parse(end.replace(' ', 'T') + 'Z');
  return Number.isNaN(a) || Number.isNaN(b) ? 0 : Math.max(0, (b - a) / 1000);
}

/** "empire_launcher_vbs" -> "empire launcher vbs". */
export function humanize(id: string): string {
  return id.replace(/_/g, ' ');
}
