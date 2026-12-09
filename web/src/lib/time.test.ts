import { describe, expect, it } from 'vitest';

import { clockTime, hourLabel, localMoment, monthRange, relativeTime } from './time';

const MEXICO_CITY = 'America/Mexico_City';

describe('the system keeps its own clock', () => {
  it('Saturday 05:30 UTC is still Friday night in Mexico City', () => {
    expect(localMoment(Date.UTC(2026, 11, 12, 5, 30), MEXICO_CITY)).toEqual({ dayType: 'weekday', hour: 23 });
  });

  it('the weekend starts at local midnight', () => {
    expect(localMoment(Date.UTC(2026, 11, 12, 6, 0), MEXICO_CITY)).toEqual({ dayType: 'weekend', hour: 0 });
    expect(localMoment(Date.UTC(2026, 11, 14, 5, 59), MEXICO_CITY)).toEqual({ dayType: 'weekend', hour: 23 });
    expect(localMoment(Date.UTC(2026, 11, 14, 6, 0), MEXICO_CITY)).toEqual({ dayType: 'weekday', hour: 0 });
  });

  it('shows clock times in the system zone, whatever the visitor uses', () => {
    expect(clockTime(Date.UTC(2026, 11, 9, 23, 42), MEXICO_CITY, 'es')).toBe('17:42');
  });
});

describe('words for time', () => {
  const now = Date.UTC(2026, 11, 9, 12, 0);

  it.each([
    [20_000, 'es', 'hace 20 segundos'],
    [3 * 60_000, 'es', 'hace 3 minutos'],
    [2 * 3_600_000, 'en', '2 hours ago'],
    [13 * 86_400_000, 'en', '13 days ago'],
  ])('%d ms ago in %s is "%s"', (elapsed, locale, expected) => {
    expect(relativeTime(now - elapsed, now, locale)).toBe(expected);
  });

  it('names a range of months once, with the year at the end', () => {
    expect(monthRange(['2026-08', '2026-09', '2026-10', '2026-11'], 'es')).toBe('ago–nov 2026');
    expect(monthRange(['2026-08', '2026-11'], 'en')).toBe('Aug–Nov 2026');
    expect(monthRange(['2026-11'], 'en')).toBe('Nov 2026');
    expect(monthRange(['2025-12', '2026-01'], 'en')).toBe('Dec 2025–Jan 2026');
  });

  it('pads hours', () => {
    expect(hourLabel(3)).toBe('03');
    expect(hourLabel(21)).toBe('21');
  });
});
