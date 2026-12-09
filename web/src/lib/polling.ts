// When may this tab read the live feed again? One rule, in one pure function:
// never sooner than one period after the previous read STARTED, and never while hidden.

export interface PollClock {
  /** When the previous fetch started, or null if there has been none. */
  lastStartedMs: number | null;
  nowMs: number;
  periodMs: number;
  /** document.visibilityState === 'hidden' */
  hidden: boolean;
}

/** Milliseconds to wait before the next fetch, or null to wait until the tab is visible. */
export function msUntilNextFetch({ lastStartedMs, nowMs, periodMs, hidden }: PollClock): number | null {
  if (hidden) return null;
  if (lastStartedMs === null) return 0;
  return Math.max(0, lastStartedMs + periodMs - nowMs);
}
