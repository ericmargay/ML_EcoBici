# The preview site

A static page, served by GitHub Pages at <https://ericmargay.github.io/ML_EcoBici/>. For each
Ecobici station it shows:

- the bikes and docks available now, read by the visitor's browser from the operator's public
  GBFS feed, at most once a minute and only while the tab is visible;
- the station's typical day: mean departures and arrivals per hour, on weekdays and at
  weekends, from the published trip history.

It shows no forecasts. Those arrive with milestone M2. Why this exists now, and why it is built
this way: [ADR 0006](../docs/adr/0006-preview-site-on-github-pages.md).

## Run it

You need Node 24.

```bash
npm ci
npm run dev        # http://localhost:5173/ML_EcoBici/ (reads the live feed, like the real site)
npm test           # unit tests; they replay the recorded feed in ../tests/fixtures/gbfs
npm run lint && npm run typecheck && npm run build
```

## Where the data comes from

| What | From | When |
|------|------|------|
| `public/data/system.json` | `systems/ecobici_cdmx/system.yaml`, through `make web-data` | when the configuration changes |
| `public/data/profiles.json` | the `demand/1` table, through `make web-data` | when the demand table is rebuilt |
| station names and places | GBFS `station_information`, from the browser | once per page load |
| bikes and docks | GBFS `station_status`, from the browser | every 60 s while the tab is visible |
| the map | [OpenFreeMap](https://openfreemap.org) tiles, drawn by [MapLibre GL JS](https://maplibre.org) | as the map moves |

The two JSON documents are contracts (`site_system/1`, `station_profiles/1`) defined in
`src/habra/web/export.py`. The page validates them, and both feeds, before using them
(`src/lib/parse.ts`).

## How it is organised

| Path | What it holds |
|------|---------------|
| `src/lib/` | Logic with no browser in it, all unit-tested: validation, what a dot means, the system's local time, when the feed may be read again, the chart's scale |
| `src/lib/store.ts` | The one place that reads the live feed, outside React |
| `src/components/` | The map, the station panel and the chart |
| `src/lib/i18n.ts` | Every visible string, in Spanish and English |
