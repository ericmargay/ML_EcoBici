// Colours with a job. Station state uses a fixed status palette (never themed, and always shown
// with a symbol and a label, never colour alone). The chart's two series use the first two
// categorical slots, with separate steps for the dark surface (see src/styles.css).

import type { StationState } from './types';

export const STATE_COLOR: Record<StationState, string> = {
  ok: '#0aac23',
  'few-bikes': '#fbb315',
  'no-bikes': '#dc3c3d',
  'no-docks': '#f18a59',
  unavailable: '#8f8f8f',
};

/** Ink for a label drawn inside a state colour: white, except near-black on the yellow. */
export const STATE_INK: Record<StationState, string> = {
  ok: '#ffffff',
  'few-bikes': '#0b0b0b',
  'no-bikes': '#ffffff',
  'no-docks': '#ffffff',
  unavailable: '#ffffff',
};

/** A symbol per state, so the legend and the panel do not depend on colour. */
export const STATE_SYMBOL: Record<StationState, string> = {
  ok: '✓',
  'few-bikes': '!',
  'no-bikes': '✕',
  'no-docks': '■',
  unavailable: '–',
};

/** Worst first: where dots overlap at low zoom, the ones that need attention stay on top. */
export const STATE_PRIORITY: Record<StationState, number> = {
  unavailable: 0,
  ok: 1,
  'few-bikes': 2,
  'no-docks': 3,
  'no-bikes': 4,
};

export const SURFACE = { light: '#ffffff', dark: '#191919' } as const;
export const INK = { light: '#191919', dark: '#efefef' } as const;
