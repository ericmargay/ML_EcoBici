// What a station's dot means. One pure function decides it, so the map, the legend and the
// panel can never disagree.

import type { Station, StationInfo, StationState, StationStatus, StatusSnapshot } from './types';

/** A station that has not reported for a day is shown as not reporting, whatever its flags say. */
export const STALE_AFTER_MS = 24 * 60 * 60 * 1000;
export const FEW_BIKES = 2;

/** Legend order: from fine to unusable. */
export const STATES: readonly StationState[] = ['ok', 'few-bikes', 'no-bikes', 'no-docks', 'unavailable'];

export function classify(status: StationStatus | null, nowMs: number): StationState {
  if (status === null || !status.installed) return 'unavailable';
  if (status.lastReportedMs === null || nowMs - status.lastReportedMs > STALE_AFTER_MS) {
    return 'unavailable';
  }
  if (!status.renting && !status.returning) return 'unavailable';
  if (!status.renting || status.bikes === 0) return 'no-bikes';
  if (!status.returning || status.docks === 0) return 'no-docks';
  if (status.bikes <= FEW_BIKES) return 'few-bikes';
  return 'ok';
}

/** Stations from station_information, each with its status (if the feed has one) and state. */
export function joinStations(
  information: readonly StationInfo[],
  snapshot: StatusSnapshot | null,
  nowMs: number,
): Station[] {
  return information.map((info) => {
    const status = snapshot?.byId.get(info.stationId) ?? null;
    return { ...info, status, state: classify(status, nowMs) };
  });
}

export function countByState(stations: readonly Station[]): Record<StationState, number> {
  const counts: Record<StationState, number> = {
    ok: 0,
    'few-bikes': 0,
    'no-bikes': 0,
    'no-docks': 0,
    unavailable: 0,
  };
  for (const station of stations) counts[station.state] += 1;
  return counts;
}
