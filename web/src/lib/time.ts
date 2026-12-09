// Local time of the bike-share system, whatever the visitor's own time zone is.

import type { DayType } from './types';

export interface LocalMoment {
  dayType: DayType;
  hour: number;
}

/** Day type and hour (0 to 23) of an instant, in the system's time zone. */
export function localMoment(instantMs: number, timeZone: string): LocalMoment {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone,
    weekday: 'short',
    hour: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(new Date(instantMs));
  const weekday = parts.find((part) => part.type === 'weekday')?.value ?? '';
  const hour = Number(parts.find((part) => part.type === 'hour')?.value ?? '0');
  return { dayType: weekday === 'Sat' || weekday === 'Sun' ? 'weekend' : 'weekday', hour };
}

const UNITS: readonly [Intl.RelativeTimeFormatUnit, number][] = [
  ['day', 24 * 60 * 60 * 1000],
  ['hour', 60 * 60 * 1000],
  ['minute', 60 * 1000],
];

/** "hace 3 minutos", "2 hours ago": how long ago `thenMs` was, seen from `nowMs`. */
export function relativeTime(thenMs: number, nowMs: number, locale: string): string {
  const format = new Intl.RelativeTimeFormat(locale, { numeric: 'auto' });
  const elapsed = nowMs - thenMs;
  for (const [unit, size] of UNITS) {
    if (Math.abs(elapsed) >= size) return format.format(-Math.round(elapsed / size), unit);
  }
  return format.format(-Math.max(0, Math.round(elapsed / 1000)), 'second');
}

/** Clock time in the system's zone, e.g. "17:42". */
export function clockTime(instantMs: number, timeZone: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, {
    timeZone,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(instantMs));
}

/** "ago–nov 2026" from ["2026-08", ..., "2026-11"]; one month gives "nov 2026". */
export function monthRange(months: readonly string[], locale: string): string {
  const first = months[0];
  const last = months[months.length - 1];
  if (first === undefined || last === undefined) return '';
  const name = (month: string, withYear: boolean): string =>
    new Intl.DateTimeFormat(locale, {
      month: 'short',
      year: withYear ? 'numeric' : undefined,
      timeZone: 'UTC',
    }).format(new Date(`${month}-01T00:00:00Z`));
  if (first === last) return name(last, true);
  const sameYear = first.slice(0, 4) === last.slice(0, 4);
  return `${name(first, !sameYear)}–${name(last, true)}`;
}

export function hourLabel(hour: number): string {
  return String(hour).padStart(2, '0');
}
