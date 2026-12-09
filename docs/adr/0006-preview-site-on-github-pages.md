# ADR 0006: Publish a static preview map on GitHub Pages before the forecasts exist

- **Status:** accepted
- **Date:** 2026-12-09
- **Milestone:** preview between M0 and M1

## Context

The roadmap put the first public page in M2, together with the forecasts and the API on
Google Cloud. Two facts checked on 2026-12-09 make a useful public slice possible much earlier,
and with no cloud at all:

- **The feed can be read from a browser.** The Ecobici GBFS feed answers with
  `Access-Control-Allow-Origin: *`, so a page can read the live state of every station
  directly.
- **The history already exists.** The `demand/1` table holds four months of departures and
  arrivals per station and 5-minute interval, which summarise into a small "typical day"
  profile per station.

A page that shows the live state and the typical day needs nothing but static files.

## Decision

- **A static site in `web/`**, built with React, TypeScript and Vite, with MapLibre GL JS for
  the map and OpenFreeMap tiles, which need no account, key or token.
- **GitHub Pages hosts it.** A GitHub Actions workflow (`pages.yml`) builds and deploys it from
  `main`.
- **Live state.** The visitor's browser fetches `station_status` every 60 seconds, only while
  the tab is visible, and `station_information` once.
- **History.** It comes from a committed, derived file, `web/public/data/profiles.json`
  (contract `station_profiles/1`). `habra web export` (`make web-data`) generates it from the
  demand table. It holds mean departures and arrivals per local hour, on weekdays and at
  weekends. No row per trip is published.
- **No forecasts yet, and the page says so.** The forecasts and their report card arrive in M2,
  on the same page.

## Alternatives considered

- **Wait for M2.** There would be nothing to look at for weeks, although the data to show is
  ready now.
- **Cloud Storage with Cloud CDN, or Cloud Run.** Both need the M1 landing zone, and HTTPS on a
  custom domain would need a load balancer (about $18 a month, from
  [costs.md](../costs.md)). Cloud Run would add a cold start or the cost of an always-warm
  instance.
- **Mapbox or another tiled service.** Every one considered needs a token.
- **OpenStreetMap's own tile servers.** Their usage policy allows light use but discourages
  apps; OpenFreeMap exists for this case.
- **Proxy the feed through our own collector.** This would need a server. The browser reading
  the feed is how GBFS is designed to be consumed.

## Consequences

- **Visitors' browsers poll the operator's feed**, at most once a minute per visible tab. This
  is how GBFS apps work, and the load is the feed host's (CloudFront) to carry.
- **The site depends on the feed keeping its CORS header and on OpenFreeMap staying up.**
  OpenFreeMap offers no SLA. If either fails, the page shows the last state it read, or an
  error, and the history still works.
- **The history file must be regenerated** when the demand table changes. It is a committed
  artefact for now; the pipeline takes it over later.
- **The data terms are still unconfirmed.** The page publishes derived data and live state
  with attribution, the same position as the README. Explicit terms will be requested from
  SEMOVI's open-data contact.
- **What M2 decides.** Whether Pages stays the host of the static front end once an API exists.
  The front end would then call the API across origins.
