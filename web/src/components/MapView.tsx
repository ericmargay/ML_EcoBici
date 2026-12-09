import {
  AttributionControl,
  LngLatBounds,
  Map as MapLibreMap,
  NavigationControl,
  setWorkerUrl,
  type ExpressionSpecification,
  type GeoJSONSource,
} from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
import { useEffect, useRef, useState } from 'react';

import { INK, STATE_COLOR, STATE_INK, STATE_PRIORITY, SURFACE } from '../lib/palette';
import type { Station, StationState } from '../lib/types';

// MapLibre looks for its worker script next to its own file, which a bundler moves. Importing
// the worker as a URL makes the build ship it, and this tells MapLibre where it went.
setWorkerUrl(workerUrl);

// OpenFreeMap: free tiles with no account, key or token. MapLibre shows their attribution.
const STYLE_URL = {
  light: 'https://tiles.openfreemap.org/styles/positron',
  dark: 'https://tiles.openfreemap.org/styles/dark',
} as const;

const SOURCE = 'stations';
const CIRCLES = 'stations-circles';
const SELECTED = 'stations-selected';
const COUNTS = 'stations-bike-counts';
/** A click within this many pixels of a dot selects it: small dots need a bigger target. */
const HIT_RADIUS_PX = 12;

interface Props {
  stations: readonly Station[];
  selectedId: string | null;
  /** Fly to this station; `nonce` changes on every request, so the same station can be asked twice. */
  focus: { stationId: string; nonce: number } | null;
  dark: boolean;
  /** HTML for the attribution control: built from our own configuration, never from the feed. */
  attribution: string[];
  onSelect: (stationId: string | null) => void;
}

type Features = GeoJSON.FeatureCollection<GeoJSON.Point, StationProperties>;

interface StationProperties {
  id: string;
  state: StationState;
  bikes: number;
  priority: number;
}

function toFeatures(stations: readonly Station[]): Features {
  return {
    type: 'FeatureCollection',
    features: stations.map((station) => ({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [station.lon, station.lat] },
      properties: {
        id: station.stationId,
        state: station.state,
        bikes: station.status?.bikes ?? 0,
        priority: STATE_PRIORITY[station.state],
      },
    })),
  };
}

function byState(values: Record<StationState, string>): ExpressionSpecification {
  return [
    'match',
    ['get', 'state'],
    'ok',
    values.ok,
    'few-bikes',
    values['few-bikes'],
    'no-bikes',
    values['no-bikes'],
    'no-docks',
    values['no-docks'],
    values.unavailable,
  ];
}

const RADIUS: ExpressionSpecification = ['interpolate', ['linear'], ['zoom'], 10, 2.5, 12, 4.5, 14, 9, 16, 13];

export function MapView({ stations, selectedId, focus, dark, attribution, onSelect }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const fitted = useRef(false);
  const [ready, setReady] = useState(false);
  // The click handler is registered once; it reads the latest callback through this ref.
  const select = useRef(onSelect);
  useEffect(() => {
    select.current = onSelect;
  }, [onSelect]);

  useEffect(() => {
    if (container.current === null) return;
    const theme = dark ? 'dark' : 'light';
    const instance = new MapLibreMap({
      container: container.current,
      style: STYLE_URL[theme],
      center: [-99.17, 19.4],
      zoom: 11.5,
      attributionControl: false,
      dragRotate: false,
      pitchWithRotate: false,
    });
    map.current = instance;
    instance.touchZoomRotate.disableRotation();
    instance.addControl(new AttributionControl({ compact: false, customAttribution: attribution }));
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right');

    instance.on('load', () => {
      instance.addSource(SOURCE, { type: 'geojson', data: toFeatures([]) });
      instance.addLayer({
        id: CIRCLES,
        type: 'circle',
        source: SOURCE,
        layout: { 'circle-sort-key': ['get', 'priority'] },
        paint: {
          'circle-radius': RADIUS,
          'circle-color': byState(STATE_COLOR),
          'circle-opacity': ['case', ['==', ['get', 'state'], 'unavailable'], 0.55, 1],
          // A ring in the surface colour separates dots that touch.
          'circle-stroke-color': SURFACE[theme],
          'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 10, 0.75, 14, 2],
        },
      });
      instance.addLayer({
        id: SELECTED,
        type: 'circle',
        source: SOURCE,
        filter: ['==', ['get', 'id'], ''],
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 7, 12, 9, 14, 14, 16, 18],
          'circle-opacity': 0,
          'circle-stroke-color': INK[theme],
          'circle-stroke-width': 2.5,
        },
      });
      instance.addLayer({
        id: COUNTS,
        type: 'symbol',
        source: SOURCE,
        minzoom: 14,
        filter: ['!=', ['get', 'state'], 'unavailable'],
        layout: {
          'text-field': ['to-string', ['get', 'bikes']],
          'text-font': ['Noto Sans Bold'],
          'text-size': ['interpolate', ['linear'], ['zoom'], 14, 10, 16, 13],
          'text-allow-overlap': true,
          'text-ignore-placement': true,
        },
        paint: { 'text-color': byState(STATE_INK) },
      });
      setReady(true);
    });

    instance.on('click', (event) => {
      const { x, y } = event.point;
      const hits = instance.queryRenderedFeatures(
        [
          [x - HIT_RADIUS_PX, y - HIT_RADIUS_PX],
          [x + HIT_RADIUS_PX, y + HIT_RADIUS_PX],
        ],
        { layers: [CIRCLES] },
      );
      let nearest: { id: string; distance: number } | null = null;
      for (const hit of hits) {
        if (hit.geometry.type !== 'Point') continue;
        const [lon, lat] = hit.geometry.coordinates as [number, number];
        const at = instance.project([lon, lat]);
        const distance = Math.hypot(at.x - x, at.y - y);
        const id = (hit.properties as StationProperties).id;
        if (nearest === null || distance < nearest.distance) nearest = { id, distance };
      }
      select.current(nearest?.id ?? null);
    });
    instance.on('mousemove', CIRCLES, () => {
      instance.getCanvas().style.cursor = 'pointer';
    });
    instance.on('mouseleave', CIRCLES, () => {
      instance.getCanvas().style.cursor = '';
    });

    return () => {
      map.current = null;
      fitted.current = false;
      setReady(false);
      instance.remove();
    };
    // The map is created once. `dark` and `attribution` are fixed for the life of the page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const instance = map.current;
    if (!ready || instance === null) return;
    void instance.getSource<GeoJSONSource>(SOURCE)?.setData(toFeatures(stations));
    if (!fitted.current && stations.length > 0) {
      const bounds = new LngLatBounds();
      for (const station of stations) bounds.extend([station.lon, station.lat]);
      instance.fitBounds(bounds, { padding: 56, animate: false });
      fitted.current = true;
    }
  }, [ready, stations]);

  useEffect(() => {
    if (!ready) return;
    map.current?.setFilter(SELECTED, ['==', ['get', 'id'], selectedId ?? '']);
  }, [ready, selectedId]);

  useEffect(() => {
    const instance = map.current;
    if (!ready || instance === null || focus === null) return;
    const station = stations.find((candidate) => candidate.stationId === focus.stationId);
    if (station === undefined) return;
    // Keep the station in the part of the map that the panel does not cover.
    const narrow = window.matchMedia('(max-width: 720px)').matches;
    const { clientHeight } = instance.getContainer();
    instance.flyTo({
      center: [station.lon, station.lat],
      zoom: Math.max(instance.getZoom(), 15),
      padding: narrow
        ? { top: 130, bottom: Math.round(clientHeight * 0.62), left: 0, right: 0 }
        : { top: 0, bottom: 0, left: 0, right: 384 },
    });
    // Fly only when a new request arrives, not every time the live data refreshes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, focus]);

  return <div ref={container} className="map" />;
}
