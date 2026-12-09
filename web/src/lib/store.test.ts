import { beforeEach, describe, expect, it } from 'vitest';

import information from '../../../tests/fixtures/gbfs/station_information.json';
import status from '../../../tests/fixtures/gbfs/station_status.json';
import realSystem from '../../public/data/system.json';
import { parseSystem } from './parse';
import { createLiveStore, type LiveStore, type StoreEnvironment } from './store';

const MINUTE = 60_000;
const system = parseSystem(realSystem);

/** A browser with a clock we move by hand, and a feed that answers from the recorded fixtures. */
class FakeBrowser implements StoreEnvironment {
  time = 0;
  hidden = false;
  feedDown = false;
  requests: { url: string; at: number }[] = [];
  private timers: { at: number; callback: () => void }[] = [];
  private visibilityListeners = new Set<() => void>();

  now = (): number => this.time;
  isHidden = (): boolean => this.hidden;

  setTimeout = (callback: () => void, ms: number): unknown => {
    const timer = { at: this.time + ms, callback };
    this.timers.push(timer);
    return timer;
  };

  clearTimeout = (handle: unknown): void => {
    this.timers = this.timers.filter((timer) => timer !== handle);
  };

  onVisibilityChange = (callback: () => void): (() => void) => {
    this.visibilityListeners.add(callback);
    return () => this.visibilityListeners.delete(callback);
  };

  fetchJson = (url: string): Promise<unknown> => {
    this.requests.push({ url, at: this.time });
    if (this.feedDown) return Promise.reject(new Error('HTTP 503'));
    return Promise.resolve(url.includes('station_information') ? information : status);
  };

  async advance(ms: number): Promise<void> {
    const end = this.time + ms;
    for (;;) {
      await settle();
      const next = this.timers.filter((timer) => timer.at <= end).sort((a, b) => a.at - b.at)[0];
      if (next === undefined) break;
      this.timers = this.timers.filter((timer) => timer !== next);
      this.time = next.at;
      next.callback();
    }
    this.time = end;
    await settle();
  }

  async setHidden(hidden: boolean): Promise<void> {
    this.hidden = hidden;
    for (const listener of this.visibilityListeners) listener();
    await this.advance(0);
  }

  statusReads(): number[] {
    return this.requests.filter((r) => r.url.includes('station_status')).map((r) => r.at);
  }
}

async function settle(): Promise<void> {
  for (let turn = 0; turn < 10; turn += 1) await Promise.resolve();
}

describe('reading the live feed', () => {
  let browser: FakeBrowser;
  let store: LiveStore;

  beforeEach(() => {
    browser = new FakeBrowser();
    store = createLiveStore(system, browser);
  });

  it('reads stations once and status once a minute', async () => {
    store.start();
    await browser.advance(5 * MINUTE);

    expect(browser.statusReads()).toEqual([0, MINUTE, 2 * MINUTE, 3 * MINUTE, 4 * MINUTE, 5 * MINUTE]);
    expect(browser.requests.filter((r) => r.url.includes('station_information'))).toHaveLength(1);
    expect(store.getState().snapshot?.byId.size).toBe(5);
    expect(store.getState().information).toHaveLength(5);
    expect(store.getState().failed).toBe(false);
  });

  it('never reads twice within a minute, however often it is started', async () => {
    store.start();
    store.start();
    await browser.advance(59_999);
    store.start();
    await browser.advance(0);

    expect(browser.statusReads()).toEqual([0]);
  });

  it('does not read while the tab is hidden, and reads on return only if a minute has passed', async () => {
    store.start();
    await browser.advance(10_000);

    await browser.setHidden(true);
    await browser.advance(20_000);
    await browser.setHidden(false); // back after 30 s: too soon
    expect(browser.statusReads()).toEqual([0]);

    await browser.setHidden(true);
    await browser.advance(10 * MINUTE);
    expect(browser.statusReads()).toEqual([0]); // nothing while hidden, even though it was due

    await browser.setHidden(false); // back after ten minutes: read now, once
    expect(browser.statusReads()).toEqual([0, 10 * MINUTE + 30_000]);
  });

  it('keeps the last good data when a read fails, and does not retry early', async () => {
    store.start();
    await browser.advance(0);
    const good = store.getState().snapshot;

    browser.feedDown = true;
    await browser.advance(MINUTE);
    expect(store.getState().failed).toBe(true);
    expect(store.getState().snapshot).toBe(good);

    await browser.advance(59_999);
    expect(browser.statusReads()).toEqual([0, MINUTE]); // no early retry

    browser.feedDown = false;
    await browser.advance(1);
    expect(browser.statusReads()).toEqual([0, MINUTE, 2 * MINUTE]);
    expect(store.getState().failed).toBe(false);
  });

  it('tells its subscribers, and stops when told to', async () => {
    let notified = 0;
    const unsubscribe = store.subscribe(() => (notified += 1));
    store.start();
    await browser.advance(MINUTE);
    expect(notified).toBe(2);

    unsubscribe();
    store.stop();
    await browser.advance(5 * MINUTE);
    expect(notified).toBe(2);
    expect(browser.statusReads()).toEqual([0, MINUTE]);
  });
});
