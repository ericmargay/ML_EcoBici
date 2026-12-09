import { describe, expect, it } from 'vitest';

import information from '../../../tests/fixtures/gbfs/station_information.json';
import status from '../../../tests/fixtures/gbfs/station_status.json';
import realProfiles from '../../public/data/profiles.json';
import realSystem from '../../public/data/system.json';
import {
  InvalidDocumentError,
  parseProfiles,
  parseStationInformation,
  parseStationStatus,
  parseSystem,
} from './parse';

const hours = (value: number): number[] => Array.from({ length: 24 }, () => value);

function profilesDocument(): Record<string, unknown> {
  return {
    contract: 'station_profiles/1',
    system_id: 'ecobici_cdmx',
    timezone: 'America/Mexico_City',
    generated_at: '2026-12-09T23:00:00Z',
    source: {
      demand_contract: 'demand/1',
      months: ['2026-11'],
      window_start: '2026-11-01T06:00:00Z',
      window_end: '2026-11-30T06:00:00Z',
      interval_minutes: 5,
    },
    unit: 'mean trips per hour',
    day_types: { weekday: { days: 20 }, weekend: { days: 9 } },
    stations: {
      '017': {
        departures: { weekday: hours(1.5), weekend: hours(0) },
        arrivals: { weekday: hours(2), weekend: hours(0.25) },
      },
    },
  };
}

describe('the recorded GBFS feeds', () => {
  it('gives each station its code, the short_name the trip history uses', () => {
    const stations = parseStationInformation(information);
    const codes = Object.fromEntries(stations.map((s) => [s.stationId, s.code]));

    expect(stations).toHaveLength(5);
    expect(codes['14']).toBe('022');
    expect(codes['313']).toBe('266-267');
    expect(stations.find((s) => s.stationId === '1')?.capacity).toBe(39);
  });

  it('turns 0/1 flags into booleans and seconds into milliseconds', () => {
    const snapshot = parseStationStatus(status);

    expect(snapshot.byId.size).toBe(5);
    expect(snapshot.lastUpdatedMs).toBe(Date.UTC(2026, 11, 9, 21, 26, 7));
    expect(snapshot.byId.get('1')).toMatchObject({ bikes: 2, docks: 36, renting: true, returning: true });
    expect(snapshot.byId.get('1')?.lastReportedMs).toBe(Date.UTC(2026, 11, 9, 21, 24, 24));
    expect(snapshot.byId.get('374')?.renting).toBe(false);
  });

  it('reads last_reported = 86400 as "never reported"', () => {
    expect(parseStationStatus(status).byId.get('291')?.lastReportedMs).toBeNull();
  });

  it.each([
    ['a flag that is not 0, 1, true or false', { is_renting: 2 }],
    ['a negative count', { num_bikes_available: -1 }],
    ['a count that is text', { num_docks_available: 'many' }],
    ['an empty station id', { station_id: '' }],
  ])('refuses %s', (_name, override) => {
    const broken = structuredClone(status) as { data: { stations: Record<string, unknown>[] } };
    Object.assign(broken.data.stations[0]!, override);
    expect(() => parseStationStatus(broken)).toThrow(InvalidDocumentError);
  });
});

describe('our own documents', () => {
  it('accepts the files that `habra web export` wrote', () => {
    const system = parseSystem(realSystem);
    const profiles = parseProfiles(realProfiles);

    expect(system.gbfs.status_refresh_seconds).toBeGreaterThanOrEqual(60);
    expect(Object.keys(profiles.stations).length).toBeGreaterThan(600);
    expect(profiles.day_types.weekday.days + profiles.day_types.weekend.days).toBeGreaterThan(0);
  });

  it('refuses a system that would poll the feed more than once a minute', () => {
    const impolite = structuredClone(realSystem);
    impolite.gbfs.status_refresh_seconds = 10;
    expect(() => parseSystem(impolite)).toThrow(/at least 60/);
  });

  it('refuses feed URLs that are not https', () => {
    const insecure = structuredClone(realSystem);
    insecure.gbfs.station_status_url = 'http://example.test/station_status.json';
    expect(() => parseSystem(insecure)).toThrow(/https/);
  });

  it('accepts a well-formed profile document', () => {
    const profiles = parseProfiles(profilesDocument());
    expect(profiles.stations['017']?.departures.weekday[8]).toBe(1.5);
  });

  it.each([
    ['another contract', (d: Record<string, unknown>) => (d.contract = 'station_profiles/2'), /contract/],
    [
      'a day with 23 hours',
      (d: Record<string, unknown>) => {
        const stations = d.stations as Record<string, { departures: { weekday: number[] } }>;
        stations['017']!.departures.weekday.pop();
      },
      /expected 24 values, got 23/,
    ],
    [
      'a negative mean',
      (d: Record<string, unknown>) => {
        const stations = d.stations as Record<string, { arrivals: { weekend: number[] } }>;
        stations['017']!.arrivals.weekend[3] = -0.1;
      },
      /negative/,
    ],
  ])('refuses %s', (_name, breakIt, message) => {
    const document = profilesDocument();
    breakIt(document);
    expect(() => parseProfiles(document)).toThrow(message);
  });
});
