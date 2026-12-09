// The live data, kept outside React. One store reads the feed for the whole page, so React
// re-renders, StrictMode's double effects and several components can never multiply requests.
//
// Rules (the project's politeness rule, applied to every visitor's browser):
//   - station_status is fetched at most once per period, counted from when a fetch started;
//   - nothing is fetched while the tab is hidden; on return, only if a period has passed;
//   - a failed fetch is not retried early: the next attempt is one period later;
//   - the last good data stays on screen when a fetch fails.

import { parseStationInformation, parseStationStatus } from './parse';
import { msUntilNextFetch } from './polling';
import type { SiteSystem, StationInfo, StatusSnapshot } from './types';

export interface LiveState {
  information: readonly StationInfo[] | null;
  snapshot: StatusSnapshot | null;
  /** When the last successful status read finished. */
  fetchedAtMs: number | null;
  /** True when the most recent attempt failed; older data, if any, is still shown. */
  failed: boolean;
}

export interface StoreEnvironment {
  now(): number;
  setTimeout(callback: () => void, ms: number): unknown;
  clearTimeout(handle: unknown): void;
  isHidden(): boolean;
  /** Calls `callback` whenever visibility changes; returns a function that stops listening. */
  onVisibilityChange(callback: () => void): () => void;
  fetchJson(url: string, signal: AbortSignal): Promise<unknown>;
}

// Function-typed properties, not methods: the store's functions are closures and can be passed
// around on their own (React's useSyncExternalStore takes `subscribe` and `getState` that way).
export interface LiveStore {
  start: () => void;
  stop: () => void;
  subscribe: (listener: () => void) => () => void;
  getState: () => LiveState;
}

export function createLiveStore(system: SiteSystem, env: StoreEnvironment): LiveStore {
  const periodMs = system.gbfs.status_refresh_seconds * 1000;
  const listeners = new Set<() => void>();
  let state: LiveState = { information: null, snapshot: null, fetchedAtMs: null, failed: false };
  let lastStartedMs: number | null = null;
  let timer: unknown = null;
  let fetching: AbortController | null = null;
  let stopListening: (() => void) | null = null;
  let running = false;

  function publish(next: LiveState): void {
    state = next;
    for (const listener of listeners) listener();
  }

  function schedule(): void {
    if (!running || timer !== null || fetching !== null) return;
    const wait = msUntilNextFetch({
      lastStartedMs,
      nowMs: env.now(),
      periodMs,
      hidden: env.isHidden(),
    });
    if (wait === null) return; // hidden: the visibility listener calls schedule() again
    timer = env.setTimeout(() => {
      timer = null;
      void read();
    }, wait);
  }

  async function read(): Promise<void> {
    if (!running || fetching !== null || env.isHidden()) {
      schedule();
      return;
    }
    const controller = new AbortController();
    fetching = controller;
    lastStartedMs = env.now();
    try {
      // Station names and places change rarely: read them once, and again only if that failed.
      const information =
        state.information ??
        parseStationInformation(
          await env.fetchJson(system.gbfs.station_information_url, controller.signal),
        );
      const snapshot = parseStationStatus(
        await env.fetchJson(system.gbfs.station_status_url, controller.signal),
      );
      if (running) publish({ information, snapshot, fetchedAtMs: env.now(), failed: false });
    } catch {
      if (running && !controller.signal.aborted) publish({ ...state, failed: true });
    } finally {
      fetching = null;
      schedule();
    }
  }

  return {
    start() {
      if (running) return;
      running = true;
      stopListening = env.onVisibilityChange(schedule);
      schedule();
    },
    stop() {
      running = false;
      if (timer !== null) env.clearTimeout(timer);
      timer = null;
      fetching?.abort();
      stopListening?.();
      stopListening = null;
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    getState: () => state,
  };
}

/** The real browser environment. */
export function browserEnvironment(): StoreEnvironment {
  return {
    now: () => Date.now(),
    setTimeout: (callback, ms) => window.setTimeout(callback, ms),
    clearTimeout: (handle) => window.clearTimeout(handle as number),
    isHidden: () => document.visibilityState === 'hidden',
    onVisibilityChange(callback) {
      document.addEventListener('visibilitychange', callback);
      return () => document.removeEventListener('visibilitychange', callback);
    },
    async fetchJson(url, signal) {
      const response = await fetch(url, { signal, credentials: 'omit', cache: 'no-store' });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return (await response.json()) as unknown;
    },
  };
}
