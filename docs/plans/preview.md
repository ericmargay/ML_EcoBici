# Preview: a live map on GitHub Pages

**Done when:** a public URL shows every station's live state and its typical day, says plainly
that the forecasts are not there yet, and deploys from `main` through CI.

Why now, and why GitHub Pages: [ADR 0006](../adr/0006-preview-site-on-github-pages.md).

## Scope

- `habra web export` (`make web-data`): from the demand table, write
  `web/public/data/system.json` (`site_system/1`) and `web/public/data/profiles.json`
  (`station_profiles/1`, mean departures and arrivals per local hour, weekdays and weekends).
- `web/`: React + TypeScript + Vite + MapLibre GL JS on OpenFreeMap tiles.
  - The map shows each station's state.
  - A panel shows the live numbers and the station's typical day.
  - Light and dark mode; Spanish, with English as a fallback.
- CI: lint, type-check, test, build and `npm audit` for the site. `pages.yml` deploys it from
  `main`.

Out of scope: forecasts, the report card and the API (M2); the system-health view and
WebSocket push (M5).

## Tasks

- [x] Export command, with tests first, and the generated files (checked against an independent
  recomputation from the demand table)
- [x] Site: map, station states, panel, chart, banner, attribution, tests; checked in a headless
  browser against recorded feed data, on desktop and phone sizes, light and dark
- [x] CI job for the site; Pages workflow; Dependabot for npm
- [ ] Pull request green, merged, site deployed and checked at its public URL
