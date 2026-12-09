// The shapes the site works with. The two documents under public/data/ are written by
// `habra web export` (src/habra/web/export.py), which defines their contracts.

export type DayType = 'weekday' | 'weekend';
export type SeriesName = 'departures' | 'arrivals';

export const DAY_TYPES: readonly DayType[] = ['weekday', 'weekend'];
export const SERIES: readonly SeriesName[] = ['departures', 'arrivals'];
export const HOURS = 24;

/** system.json, contract `site_system/1`. */
export interface SiteSystem {
  contract: 'site_system/1';
  system_id: string;
  name: string;
  city: string;
  timezone: string;
  gbfs: {
    language: string;
    station_information_url: string;
    station_status_url: string;
    status_refresh_seconds: number;
  };
  attribution: { source: string; url: string; licence: string }[];
  repository_url: string;
}

export type HourlyByDayType = Record<DayType, number[]>;

export interface StationProfile {
  departures: HourlyByDayType;
  arrivals: HourlyByDayType;
}

/** profiles.json, contract `station_profiles/1`: mean trips per local hour, per day type. */
export interface StationProfiles {
  contract: 'station_profiles/1';
  system_id: string;
  timezone: string;
  generated_at: string;
  source: {
    demand_contract: string;
    months: string[];
    window_start: string;
    window_end: string;
    interval_minutes: number;
  };
  unit: string;
  day_types: Record<DayType, { days: number }>;
  stations: Record<string, StationProfile>;
}

/** One station from GBFS station_information. `code` is short_name, e.g. "022" or "266-267". */
export interface StationInfo {
  stationId: string;
  code: string;
  name: string;
  lat: number;
  lon: number;
  capacity: number | null;
}

/** One station from GBFS station_status, with flags as booleans and times in milliseconds. */
export interface StationStatus {
  stationId: string;
  bikes: number;
  bikesDisabled: number | null;
  docks: number;
  docksDisabled: number | null;
  installed: boolean;
  renting: boolean;
  returning: boolean;
  /** null when the station has never reported (the feed sends 86400 for that). */
  lastReportedMs: number | null;
}

export interface StatusSnapshot {
  lastUpdatedMs: number;
  byId: ReadonlyMap<string, StationStatus>;
}

export type StationState = 'ok' | 'few-bikes' | 'no-bikes' | 'no-docks' | 'unavailable';

export interface Station extends StationInfo {
  status: StationStatus | null;
  state: StationState;
}
