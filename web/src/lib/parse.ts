// Everything that enters the page from outside is checked here before the rest of the code
// trusts it: our own two documents, and the two GBFS feeds read from the operator.

import {
  DAY_TYPES,
  HOURS,
  SERIES,
  type HourlyByDayType,
  type SiteSystem,
  type StationInfo,
  type StationProfile,
  type StationProfiles,
  type StationStatus,
  type StatusSnapshot,
} from './types';

/** Some stations report last_reported = 86400 (2 January 1970): it means "never". */
const EARLIEST_PLAUSIBLE_SECONDS = Date.UTC(2010, 0, 1) / 1000;

export class InvalidDocumentError extends Error {}

type Json = Record<string, unknown>;

function object(value: unknown, what: string): Json {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) {
    throw new InvalidDocumentError(`${what}: expected an object`);
  }
  return value as Json;
}

function text(value: unknown, what: string): string {
  if (typeof value !== 'string' || value === '') {
    throw new InvalidDocumentError(`${what}: expected a non-empty string`);
  }
  return value;
}

function finite(value: unknown, what: string): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    throw new InvalidDocumentError(`${what}: expected a number`);
  }
  return value;
}

function count(value: unknown, what: string): number {
  const number = finite(value, what);
  if (number < 0 || !Number.isInteger(number)) {
    throw new InvalidDocumentError(`${what}: expected a whole number, zero or more`);
  }
  return number;
}

function optionalCount(value: unknown, what: string): number | null {
  return value === undefined || value === null ? null : count(value, what);
}

function list(value: unknown, what: string): unknown[] {
  if (!Array.isArray(value)) {
    throw new InvalidDocumentError(`${what}: expected a list`);
  }
  return value;
}

/** GBFS 1.0 sends flags as 0 or 1; later versions send booleans. Nothing else is accepted. */
function flag(value: unknown, what: string): boolean {
  if (value === true || value === 1) return true;
  if (value === false || value === 0) return false;
  throw new InvalidDocumentError(`${what}: expected 0, 1, true or false`);
}

function httpsUrl(value: unknown, what: string): string {
  const url = text(value, what);
  if (!url.startsWith('https://')) {
    throw new InvalidDocumentError(`${what}: expected an https URL`);
  }
  return url;
}

export function parseSystem(value: unknown): SiteSystem {
  const doc = object(value, 'system.json');
  if (doc.contract !== 'site_system/1') {
    throw new InvalidDocumentError(`system.json: unknown contract ${String(doc.contract)}`);
  }
  const gbfs = object(doc.gbfs, 'system.json gbfs');
  const refresh = finite(gbfs.status_refresh_seconds, 'status_refresh_seconds');
  if (refresh < 60) {
    // The politeness rule of the project: a tab never reads the feed more than once a minute.
    throw new InvalidDocumentError('status_refresh_seconds must be at least 60');
  }
  return {
    contract: 'site_system/1',
    system_id: text(doc.system_id, 'system_id'),
    name: text(doc.name, 'name'),
    city: text(doc.city, 'city'),
    timezone: text(doc.timezone, 'timezone'),
    gbfs: {
      language: text(gbfs.language, 'gbfs.language'),
      station_information_url: httpsUrl(gbfs.station_information_url, 'station_information_url'),
      station_status_url: httpsUrl(gbfs.station_status_url, 'station_status_url'),
      status_refresh_seconds: refresh,
    },
    attribution: list(doc.attribution, 'attribution').map((entry, index) => {
      const credit = object(entry, `attribution[${index}]`);
      return {
        source: text(credit.source, 'attribution source'),
        url: httpsUrl(credit.url, 'attribution url'),
        licence: text(credit.licence, 'attribution licence'),
      };
    }),
    repository_url: httpsUrl(doc.repository_url, 'repository_url'),
  };
}

function hourly(value: unknown, what: string): HourlyByDayType {
  const byType = object(value, what);
  const result = {} as HourlyByDayType;
  for (const dayType of DAY_TYPES) {
    const values = list(byType[dayType], `${what}.${dayType}`);
    if (values.length !== HOURS) {
      throw new InvalidDocumentError(`${what}.${dayType}: expected ${HOURS} values, got ${values.length}`);
    }
    result[dayType] = values.map((v, hour) => {
      const mean = finite(v, `${what}.${dayType}[${hour}]`);
      if (mean < 0) throw new InvalidDocumentError(`${what}.${dayType}[${hour}]: negative`);
      return mean;
    });
  }
  return result;
}

export function parseProfiles(value: unknown): StationProfiles {
  const doc = object(value, 'profiles.json');
  if (doc.contract !== 'station_profiles/1') {
    throw new InvalidDocumentError(`profiles.json: unknown contract ${String(doc.contract)}`);
  }
  const source = object(doc.source, 'source');
  const dayTypes = object(doc.day_types, 'day_types');
  const stations: Record<string, StationProfile> = {};
  for (const [code, entry] of Object.entries(object(doc.stations, 'stations'))) {
    const profile = object(entry, `stations.${code}`);
    stations[code] = {
      departures: hourly(profile[SERIES[0]!], `stations.${code}.departures`),
      arrivals: hourly(profile[SERIES[1]!], `stations.${code}.arrivals`),
    };
  }
  return {
    contract: 'station_profiles/1',
    system_id: text(doc.system_id, 'system_id'),
    timezone: text(doc.timezone, 'timezone'),
    generated_at: text(doc.generated_at, 'generated_at'),
    source: {
      demand_contract: text(source.demand_contract, 'demand_contract'),
      months: list(source.months, 'months').map((month) => text(month, 'month')),
      window_start: text(source.window_start, 'window_start'),
      window_end: text(source.window_end, 'window_end'),
      interval_minutes: finite(source.interval_minutes, 'interval_minutes'),
    },
    unit: text(doc.unit, 'unit'),
    day_types: {
      weekday: { days: count(object(dayTypes.weekday, 'weekday').days, 'weekday days') },
      weekend: { days: count(object(dayTypes.weekend, 'weekend').days, 'weekend days') },
    },
    stations,
  };
}

function gbfsStations(value: unknown, feed: string): { doc: Json; stations: Json[] } {
  const doc = object(value, feed);
  const data = object(doc.data, `${feed} data`);
  const stations = list(data.stations, `${feed} stations`).map((s, i) => object(s, `${feed}[${i}]`));
  return { doc, stations };
}

export function parseStationInformation(value: unknown): StationInfo[] {
  const { stations } = gbfsStations(value, 'station_information');
  return stations.map((station) => {
    const stationId = text(station.station_id, 'station_id');
    const lat = finite(station.lat, `lat of ${stationId}`);
    const lon = finite(station.lon, `lon of ${stationId}`);
    if (lat < -90 || lat > 90 || lon < -180 || lon > 180) {
      throw new InvalidDocumentError(`station ${stationId}: coordinates out of range`);
    }
    return {
      stationId,
      // The trip history calls stations by this code; fall back to the id if a system has none.
      code: typeof station.short_name === 'string' && station.short_name !== '' ? station.short_name : stationId,
      name: text(station.name, `name of ${stationId}`),
      lat,
      lon,
      capacity: optionalCount(station.capacity, `capacity of ${stationId}`),
    };
  });
}

export function parseStationStatus(value: unknown): StatusSnapshot {
  const { doc, stations } = gbfsStations(value, 'station_status');
  const byId = new Map<string, StationStatus>();
  for (const station of stations) {
    const stationId = text(station.station_id, 'station_id');
    const reported = station.last_reported;
    byId.set(stationId, {
      stationId,
      bikes: count(station.num_bikes_available, `bikes of ${stationId}`),
      bikesDisabled: optionalCount(station.num_bikes_disabled, `disabled bikes of ${stationId}`),
      docks: count(station.num_docks_available, `docks of ${stationId}`),
      docksDisabled: optionalCount(station.num_docks_disabled, `disabled docks of ${stationId}`),
      installed: flag(station.is_installed, `is_installed of ${stationId}`),
      renting: flag(station.is_renting, `is_renting of ${stationId}`),
      returning: flag(station.is_returning, `is_returning of ${stationId}`),
      lastReportedMs:
        typeof reported === 'number' && reported >= EARLIEST_PLAUSIBLE_SECONDS ? reported * 1000 : null,
    });
  }
  return { lastUpdatedMs: finite(doc.last_updated, 'last_updated') * 1000, byId };
}
