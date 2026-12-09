import { describe, expect, it } from 'vitest';

import { linear, niceTicks } from './scale';

describe('y-axis ticks', () => {
  it.each([
    [24.55, [0, 10, 20, 30]],
    [5, [0, 2, 4, 6]],
    [0.8, [0, 0.2, 0.4, 0.6, 0.8]],
    [0.04, [0, 0.01, 0.02, 0.03, 0.04]],
    [100, [0, 50, 100]],
    [0, [0, 1]],
  ])('up to %d: %j', (max, expected) => {
    expect(niceTicks(max)).toEqual(expected);
  });

  it('always starts at zero and reaches the data', () => {
    for (const max of [0.3, 1, 7.7, 36.33, 250]) {
      const ticks = niceTicks(max);
      expect(ticks[0]).toBe(0);
      expect(ticks[ticks.length - 1]).toBeGreaterThanOrEqual(max);
    }
  });
});

it('maps values to pixels', () => {
  expect(linear(5, 10, 100, 0)).toBe(50);
  expect(linear(0, 0, 100, 0)).toBe(100);
});
