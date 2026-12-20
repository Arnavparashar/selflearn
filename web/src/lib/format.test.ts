import { describe, expect, it } from 'vitest';
import {
  formatCompact,
  formatDuration,
  formatInt,
  formatMs,
  formatPct,
  formatPoints,
  formatTime,
  humanize,
  shortRunId,
  spanSeconds,
} from './format';

describe('number formatting', () => {
  it('formats integers with separators', () => {
    expect(formatInt(1234567)).toBe('1,234,567');
    expect(formatInt(2.6)).toBe('3');
  });

  it('shortens large numbers', () => {
    expect(formatCompact(950)).toBe('950');
    expect(formatCompact(1500)).toBe('1.5k');
    expect(formatCompact(21234)).toBe('21k');
    expect(formatCompact(2_500_000)).toBe('2.5M');
  });

  it('formats rates and point changes', () => {
    expect(formatPct(0.375)).toBe('37.5%');
    expect(formatPct(0.275, 0)).toBe('28%');
    expect(formatPoints(0.1)).toBe('+10.0 pts');
    expect(formatPoints(-0.025)).toBe('-2.5 pts');
    expect(formatPoints(0)).toBe('0.0 pts');
  });
});

describe('time formatting', () => {
  it('formats model latency', () => {
    expect(formatMs(640)).toBe('640 ms');
    expect(formatMs(18906)).toBe('18.9 s');
    expect(formatMs(125000)).toBe('2m 05s');
  });

  it('formats durations', () => {
    expect(formatDuration(45)).toBe('45s');
    expect(formatDuration(2170)).toBe('36m 10s');
    expect(formatDuration(3725)).toBe('1h 02m 05s');
  });

  it('formats a timestamp in UTC and leaves bad input alone', () => {
    expect(formatTime('2026-11-03T11:05:44.147+00:00')).toBe('2026-11-03 11:05 UTC');
    expect(formatTime('not a date')).toBe('not a date');
  });

  it('measures the span between log timestamps', () => {
    expect(spanSeconds('2020-01-01 10:00:00.000', '2020-01-01 10:02:30.500')).toBe(150.5);
    expect(spanSeconds(null, '2020-01-01 10:00:00.000')).toBe(0);
    expect(spanSeconds('2020-01-01 10:05:00.000', '2020-01-01 10:00:00.000')).toBe(0);
    expect(spanSeconds('x', 'y')).toBe(0);
  });
});

describe('text helpers', () => {
  it('shortens run ids and humanizes dataset ids', () => {
    expect(shortRunId('run_af579146233c')).toBe('run_af5791');
    expect(shortRunId('run_1')).toBe('run_1');
    expect(humanize('empire_launcher_vbs')).toBe('empire launcher vbs');
  });
});
