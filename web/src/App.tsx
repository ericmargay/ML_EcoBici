import { useCallback, useEffect, useId, useMemo, useState, useSyncExternalStore } from 'react';

import { MapView } from './components/MapView';
import { StateBadge, StationPanel, type ProfilesState } from './components/StationPanel';
import { pickLang, STRINGS } from './lib/i18n';
import { parseProfiles } from './lib/parse';
import { countByState, joinStations, STATES } from './lib/stations';
import type { LiveStore } from './lib/store';
import { clockTime } from './lib/time';
import type { SiteSystem } from './lib/types';

interface Props {
  system: SiteSystem;
  store: LiveStore;
  dark: boolean;
}

/** The current time, refreshed often enough for "3 minutes ago" to stay true. */
function useNow(everyMs: number): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), everyMs);
    return () => window.clearInterval(timer);
  }, [everyMs]);
  return now;
}

function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (character) => `&#${character.charCodeAt(0)};`);
}

export function App({ system, store, dark }: Props) {
  const strings = STRINGS[useMemo(() => pickLang(navigator.language), [])];
  const live = useSyncExternalStore(store.subscribe, store.getState);
  const now = useNow(30_000);
  const [profiles, setProfiles] = useState<ProfilesState>('loading');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [focus, setFocus] = useState<{ stationId: string; nonce: number } | null>(null);
  const [query, setQuery] = useState('');
  const searchListId = useId();

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${import.meta.env.BASE_URL}data/profiles.json`, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json() as Promise<unknown>;
      })
      .then((document) => setProfiles(parseProfiles(document)))
      .catch(() => {
        if (!controller.signal.aborted) setProfiles('failed');
      });
    return () => controller.abort();
  }, []);

  const stations = useMemo(
    () => (live.information === null ? [] : joinStations(live.information, live.snapshot, now)),
    [live.information, live.snapshot, now],
  );
  const counts = useMemo(() => countByState(stations), [stations]);
  const selected = stations.find((station) => station.stationId === selectedId) ?? null;
  const searchOptions = useMemo(
    () => stations.map((station) => ({ id: station.stationId, label: `${station.code} · ${station.name}` })),
    [stations],
  );

  const attribution = useMemo(() => {
    const credit = system.attribution[0];
    const data =
      credit === undefined
        ? escapeHtml(strings.dataCredit)
        : `<a href="${escapeHtml(credit.url)}" target="_blank" rel="noopener">${escapeHtml(strings.dataCredit)}</a>`;
    const code = `<a href="${escapeHtml(system.repository_url)}" target="_blank" rel="noopener">${escapeHtml(strings.sourceCode)}</a>`;
    return [data, code];
  }, [system, strings]);

  const close = useCallback(() => setSelectedId(null), []);

  function onSearch(text: string): void {
    setQuery(text);
    const match = searchOptions.find((option) => option.label === text);
    if (match !== undefined) {
      setSelectedId(match.id);
      setFocus((previous) => ({ stationId: match.id, nonce: (previous?.nonce ?? 0) + 1 }));
    }
  }

  return (
    <div className={selected === null ? 'app' : 'app has-panel'}>
      <MapView
        stations={stations}
        selectedId={selectedId}
        focus={focus}
        dark={dark}
        attribution={attribution}
        onSelect={setSelectedId}
      />

      <div className="overlay top-left">
        <section className="card title-card">
          <h1>¿Habrá bici?</h1>
          <p className="tagline">{strings.tagline(system.name)}</p>
          <p className="banner">
            {strings.preview}{' '}
            <a href={`${system.repository_url}/blob/main/docs/plans/README.md`} target="_blank" rel="noopener">
              {strings.roadmap}
            </a>
          </p>
          <label className="search">
            <span className="visually-hidden">{strings.searchLabel}</span>
            <input
              type="search"
              list={searchListId}
              value={query}
              placeholder={strings.searchPlaceholder}
              onChange={(event) => onSearch(event.target.value)}
              disabled={stations.length === 0}
            />
            <datalist id={searchListId}>
              {searchOptions.map((option) => (
                <option key={option.id} value={option.label} />
              ))}
            </datalist>
          </label>
          <p className="muted status-line" role="status">
            {live.information === null && !live.failed && strings.loading}
            {live.snapshot !== null &&
              `${strings.stationsCount(stations.length)} · ${strings.feedTime(
                clockTime(live.snapshot.lastUpdatedMs, system.timezone, strings.locale),
                system.city,
              )}`}
            {live.failed && <span className="notice"> {strings.refreshFailed}</span>}
          </p>
        </section>
      </div>

      <div className="overlay bottom-left">
        <section className="card legend" aria-label={strings.legendTitle}>
          <h2>{strings.legendTitle}</h2>
          <ul>
            {STATES.map((state) => (
              <li key={state}>
                <StateBadge state={state} label={strings.states[state]} />
                {stations.length > 0 && <span className="count">{counts[state]}</span>}
              </li>
            ))}
          </ul>
        </section>
      </div>

      {selected !== null && (
        <StationPanel
          station={selected}
          system={system}
          profiles={profiles}
          feedUpdatedMs={live.snapshot?.lastUpdatedMs ?? null}
          nowMs={now}
          strings={strings}
          onClose={close}
        />
      )}
    </div>
  );
}
