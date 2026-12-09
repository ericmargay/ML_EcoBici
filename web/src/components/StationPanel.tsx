import { useEffect, useRef } from 'react';

import type { Strings } from '../lib/i18n';
import { STATE_COLOR, STATE_INK, STATE_SYMBOL } from '../lib/palette';
import { clockTime, localMoment, monthRange, relativeTime } from '../lib/time';
import type { SiteSystem, Station, StationProfiles, StationState } from '../lib/types';
import { ProfileChart } from './ProfileChart';

export type ProfilesState = StationProfiles | 'loading' | 'failed';

interface Props {
  station: Station;
  system: SiteSystem;
  profiles: ProfilesState;
  feedUpdatedMs: number | null;
  nowMs: number;
  strings: Strings;
  onClose: () => void;
}

export function StateBadge({ state, label }: { state: StationState; label: string }) {
  return (
    <span className="state">
      <span className="state-dot" style={{ background: STATE_COLOR[state], color: STATE_INK[state] }} aria-hidden="true">
        {STATE_SYMBOL[state]}
      </span>
      {label}
    </span>
  );
}

export function StationPanel({ station, system, profiles, feedUpdatedMs, nowMs, strings, onClose }: Props) {
  const closeButton = useRef<HTMLButtonElement>(null);
  const status = station.status;

  // Move keyboard focus into the panel when a station is opened, and close it with Escape.
  useEffect(() => {
    closeButton.current?.focus({ preventScroll: true });
  }, [station.stationId]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const facts: [string, string][] = [];
  if (status !== null) {
    facts.push([strings.freeDocks, String(status.docks)]);
    if (status.bikesDisabled !== null) facts.push([strings.disabledBikes, String(status.bikesDisabled)]);
    if (status.docksDisabled !== null) facts.push([strings.disabledDocks, String(status.docksDisabled)]);
  }
  if (station.capacity !== null) facts.push([strings.capacity, String(station.capacity)]);
  if (status !== null) {
    facts.push([
      strings.lastReport,
      status.lastReportedMs === null
        ? strings.neverReported
        : relativeTime(status.lastReportedMs, nowMs, strings.locale),
    ]);
  }

  return (
    <aside className="panel" aria-label={station.name}>
      <header>
        <div>
          <p className="eyebrow">{strings.stationCode(station.code)}</p>
          <h2>{station.name}</h2>
        </div>
        <button ref={closeButton} type="button" className="close" onClick={onClose} aria-label={strings.close}>
          ×
        </button>
      </header>

      <StateBadge state={station.state} label={strings.states[station.state]} />

      {status === null ? (
        <p className="muted">{strings.noLiveData}</p>
      ) : (
        <p className="hero">
          <span className="hero-number">{status.bikes}</span> {strings.bikesAvailable(status.bikes)}
        </p>
      )}

      <dl className="facts">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {feedUpdatedMs !== null && (
        <p className="muted">{strings.feedTime(clockTime(feedUpdatedMs, system.timezone, strings.locale), system.city)}</p>
      )}

      {profiles === 'loading' && <p className="muted">{strings.profilesLoading}</p>}
      {profiles === 'failed' && <p className="muted">{strings.profilesFailed}</p>}
      {typeof profiles === 'object' &&
        (profiles.stations[station.code] === undefined ? (
          <p className="muted">{strings.noProfile}</p>
        ) : (
          <ProfileChart
            // A new chart per station: the day-type toggle and the crosshair start fresh.
            key={station.stationId}
            profile={profiles.stations[station.code]!}
            now={localMoment(nowMs, system.timezone)}
            subtitle={strings.chartSubtitle(
              monthRange(profiles.source.months, strings.locale),
              profiles.day_types.weekday.days,
              profiles.day_types.weekend.days,
            )}
            strings={strings}
          />
        ))}
    </aside>
  );
}
