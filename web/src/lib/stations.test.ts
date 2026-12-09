import { describe, expect, it } from 'vitest';

import information from '../../../tests/fixtures/gbfs/station_information.json';
import status from '../../../tests/fixtures/gbfs/station_status.json';
import { parseStationInformation, parseStationStatus } from './parse';
import { classify, countByState, joinStations, STALE_AFTER_MS } from './stations';
import type { StationStatus } from './types';

const NOW = Date.UTC(2026, 11, 9, 21, 30);

function station(overrides: Partial<StationStatus> = {}): StationStatus {
  return {
    stationId: '1',
    bikes: 8,
    bikesDisabled: 0,
    docks: 12,
    docksDisabled: 0,
    installed: true,
    renting: true,
    returning: true,
    lastReportedMs: NOW - 60_000,
    ...overrides,
  };
}

describe('what a dot means', () => {
  it.each([
    ['bikes and docks', station(), 'ok'],
    ['three bikes', station({ bikes: 3 }), 'ok'],
    ['two bikes', station({ bikes: 2 }), 'few-bikes'],
    ['one bike', station({ bikes: 1 }), 'few-bikes'],
    ['no bikes', station({ bikes: 0 }), 'no-bikes'],
    ['bikes it does not rent', station({ renting: false }), 'no-bikes'],
    ['no free docks', station({ docks: 0 }), 'no-docks'],
    ['docks it does not accept returns to', station({ returning: false }), 'no-docks'],
    ['neither bikes nor docks', station({ bikes: 0, docks: 0 }), 'no-bikes'],
    ['neither renting nor returning', station({ renting: false, returning: false }), 'unavailable'],
    ['not installed', station({ installed: false }), 'unavailable'],
    ['never reported', station({ lastReportedMs: null }), 'unavailable'],
    ['silent for more than a day', station({ lastReportedMs: NOW - STALE_AFTER_MS - 1 }), 'unavailable'],
    ['silent for exactly a day', station({ lastReportedMs: NOW - STALE_AFTER_MS }), 'ok'],
  ] as const)('%s -> %s', (_name, status_, expected) => {
    expect(classify(status_, NOW)).toBe(expected);
  });

  it('a station the feed says nothing about is unavailable', () => {
    expect(classify(null, NOW)).toBe('unavailable');
  });
});

describe('joining the two feeds', () => {
  const info = parseStationInformation(information);
  const snapshot = parseStationStatus(status);

  it('gives every station its status and state', () => {
    const stations = joinStations(info, snapshot, NOW);
    const states = Object.fromEntries(stations.map((s) => [s.stationId, s.state]));

    expect(states).toEqual({
      '1': 'few-bikes', // 2 bikes
      '14': 'ok', // 11 bikes, 21 docks
      '291': 'unavailable', // never reported
      '313': 'ok',
      '374': 'unavailable', // last report 13 days old
    });
    expect(countByState(stations)).toMatchObject({ ok: 2, 'few-bikes': 1, unavailable: 2 });
  });

  it('keeps stations whose status is missing, as unavailable', () => {
    const stations = joinStations(info, null, NOW);

    expect(stations).toHaveLength(5);
    expect(stations.every((s) => s.status === null && s.state === 'unavailable')).toBe(true);
  });
});
