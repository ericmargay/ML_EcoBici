import { expect, it } from 'vitest';

import { msUntilNextFetch } from './polling';

const MINUTE = 60_000;

it.each([
  ['the first read happens at once', { lastStartedMs: null, nowMs: 5_000, hidden: false }, 0],
  ['ten seconds after a read: wait fifty more', { lastStartedMs: 0, nowMs: 10_000, hidden: false }, 50_000],
  ['a period later: read now', { lastStartedMs: 0, nowMs: MINUTE, hidden: false }, 0],
  ['long overdue: read now, once', { lastStartedMs: 0, nowMs: 10 * MINUTE, hidden: false }, 0],
  ['hidden: do not read', { lastStartedMs: 0, nowMs: 10 * MINUTE, hidden: true }, null],
  ['hidden, never read: still do not read', { lastStartedMs: null, nowMs: 0, hidden: true }, null],
])('%s', (_name, clock, expected) => {
  expect(msUntilNextFetch({ ...clock, periodMs: MINUTE })).toBe(expected);
});
