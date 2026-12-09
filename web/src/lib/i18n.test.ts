import { expect, it } from 'vitest';

import { pickLang, STRINGS } from './i18n';

it.each([
  ['es-MX', 'es'],
  ['es', 'es'],
  ['ES-419', 'es'],
  ['en-US', 'en'],
  ['fr', 'en'],
  [undefined, 'es'],
])('browser language %s -> %s', (browser, expected) => {
  expect(pickLang(browser)).toBe(expected);
});

it('has the same strings in both languages', () => {
  expect(Object.keys(STRINGS.en).sort()).toEqual(Object.keys(STRINGS.es).sort());
  expect(Object.keys(STRINGS.en.states).sort()).toEqual(Object.keys(STRINGS.es.states).sort());
});

it('never promises a forecast', () => {
  for (const strings of Object.values(STRINGS)) {
    expect(strings.preview).toMatch(/M2/);
    expect(strings.chartSubtitle('x', 1, 1)).toMatch(/no un pronóstico|not a forecast/);
  }
});
